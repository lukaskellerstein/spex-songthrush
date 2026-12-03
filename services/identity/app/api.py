"""The identity API, served behind /api/identity (AD-2)."""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from songthrush_common import auth, clock, outbox
from songthrush_common.auth import Principal, public, require
from songthrush_common.db import SessionDep
from songthrush_common.errors import ApiError

from . import ratelimit, rules, security, service
from .models import Account, SigninLink

SESSION_COOKIE = "st_session"

router = APIRouter()

Anyone = [Depends(public)]
Signed = Depends(require("parent", "office", "director", "teacher"))
Manager = Depends(require("office"))  # office, and so the director
Staff = Depends(require("office", "director", "teacher"))  # who has a password


class PasswordSignIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=1024)


class LinkRequest(BaseModel):
    email: str = Field(max_length=254)


class LinkSignIn(BaseModel):
    token: str = Field(max_length=200)


class NewAccount(BaseModel):
    email: str = Field(max_length=254)
    name: str = Field(min_length=1, max_length=200)
    role: Literal["parent", "office", "director", "teacher"]
    password: str = Field(max_length=1024)


class NewPassword(BaseModel):
    password: str = Field(max_length=1024)


class OwnPassword(BaseModel):
    current: str = Field(max_length=1024)
    password: str = Field(max_length=1024)


def _client_address(request: Request) -> str:
    # Set (and overwritten) by the gateway.
    return request.headers.get("X-Real-IP") or (request.client.host if request.client else "?")


def _me(account: Account) -> dict:
    return {
        "id": str(account.id),
        "role": account.role,
        "name": account.name,
        "email": account.email,
        "family_id": str(account.family_id) if account.family_id else None,
        "language": account.language,
    }


def _account_row(account: Account) -> dict:
    return {
        "id": str(account.id),
        "email": account.email,
        "name": account.name,
        "role": account.role,
        "active": account.active,
    }


def _sign_in(request: Request, db_session, account: Account) -> str:
    """A fresh session for `account`; any session this browser had ends."""
    old = request.cookies.get(SESSION_COOKIE)
    if old:
        service.end_session(db_session, old)
    return service.start_session(db_session, account)


def _set_cookie(request: Request, response: Response, token: str, role: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(rules.session_ttl(role).total_seconds()),
        path="/",
        httponly=True,
        samesite="lax",
        secure=request.app.state.settings.cookie_secure,
    )


# --- signing in ------------------------------------------------------------------------


@router.post("/signin/password", dependencies=Anyone)
def sign_in_with_password(body: PasswordSignIn, request: Request, response: Response):
    email = rules.normalise_email(body.email)
    by_email = f"password:email:{email}"
    by_address = f"password:address:{_client_address(request)}"
    token = account = None
    # Its own transaction: a refused attempt must still be counted, so raise after it.
    with request.app.state.db.session() as session:
        limited = ratelimit.exceeded(
            session,
            {
                by_email: rules.PASSWORD_FAILURES_PER_EMAIL,
                by_address: rules.PASSWORD_FAILURES_PER_ADDRESS,
            },
        )
        if not limited:
            # Locked, so a reset or deactivation under way also ends the session made here.
            found = service.staff_by_email(session, email, lock=True)
            usable = found if found is not None and found.active else None
            if security.verify_password(usable.password_hash if usable else None, body.password):
                account = usable
                token = _sign_in(request, session, account)
            else:
                ratelimit.record(session, (by_email, by_address))
    if limited:
        raise ratelimit.too_many_attempts()
    if account is None:
        raise ApiError(401, "invalid_credentials", "Wrong email or password")
    _set_cookie(request, response, token, account.role)
    return _me(account)


@router.post("/signin/link-request", status_code=202, dependencies=Anyone)
def request_signin_link(body: LinkRequest, request: Request):
    """The same answer for every address; only parents are sent anything."""
    email = rules.normalise_email(body.email)
    by_email = f"link:email:{email}"
    by_address = f"link:address:{_client_address(request)}"
    settings = request.app.state.settings
    with request.app.state.db.session() as session:
        limited = ratelimit.exceeded(
            session,
            {
                by_email: rules.LINK_REQUESTS_PER_EMAIL,
                by_address: rules.LINK_REQUESTS_PER_ADDRESS,
            },
        )
        if not limited:
            ratelimit.record(session, (by_email, by_address))
            # Locked, so an email change under way either drops the address from this
            # result or waits and then ends the link made here.
            parents = session.scalars(
                select(Account)
                .where(Account.email == email, Account.role == "parent", Account.active)
                .with_for_update(read=True)
            )
            for parent in parents.all():
                token = security.new_token()
                expires_at = clock.now() + rules.LINK_TTL
                session.add(
                    SigninLink(
                        token_hash=security.token_hash(token),
                        account_id=parent.id,
                        expires_at=expires_at,
                    )
                )
                outbox.publish(
                    session,
                    "identity.signin_link_requested",
                    {
                        "family_id": parent.family_id,
                        "email": parent.email,
                        "name": parent.name,
                        "language": parent.language or "cs",
                        "url": rules.signin_link_url(settings.public_url, token),
                        "expires_at": expires_at,
                    },
                )
    if limited:
        raise ratelimit.too_many_attempts()
    return {"status": "accepted"}


@router.post("/signin/link", dependencies=Anyone)
def sign_in_with_link(body: LinkSignIn, request: Request, response: Response, session: SessionDep):
    invalid = ApiError(401, "link_invalid", "The link is used, expired or unknown")
    now = clock.now()
    this_link = SigninLink.token_hash == security.token_hash(body.token)
    account_id = session.scalar(select(SigninLink.account_id).where(this_link))
    # The account first (as the family handler does), so an email change under way
    # either ends this link or also ends the session made here.
    account = (
        session.get(Account, account_id, with_for_update={"read": True}) if account_id else None
    )
    if account is None or not account.active or account.role != "parent":
        raise invalid
    # One statement, so two simultaneous uses cannot both succeed.
    used = session.scalar(
        update(SigninLink)
        .where(this_link, SigninLink.used_at.is_(None), SigninLink.expires_at > now)
        .values(used_at=now)
        .returning(SigninLink.id)
    )
    if used is None:
        raise invalid
    token = _sign_in(request, session, account)
    _set_cookie(request, response, token, account.role)
    return _me(account)


@router.post("/signout", status_code=204, dependencies=Anyone)
def sign_out(request: Request, response: Response, session: SessionDep):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        service.end_session(session, token)
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me")
def me(session: SessionDep, principal: Principal = Signed):
    account = session.get(Account, principal.id)
    if account is None or not account.active:
        raise ApiError(401, "not_signed_in", "Not signed in")
    return _me(account)


@router.post("/me/password", status_code=204)
def change_own_password(
    body: OwnPassword, request: Request, response: Response, principal: Principal = Staff
):
    """Every other session of the account ends; this browser gets a new one. A wrong
    current password counts against the same limits as a failed sign-in."""
    _check_password(body.password)
    token = role = None
    # Its own transaction: a refused attempt must still be counted, so raise after it.
    with request.app.state.db.session() as session:
        account = session.get(Account, principal.id)
        if account is None or not account.active:
            raise ApiError(401, "not_signed_in", "Not signed in")
        by_email = f"password:email:{account.email}"
        by_address = f"password:address:{_client_address(request)}"
        limited = ratelimit.exceeded(
            session,
            {
                by_email: rules.PASSWORD_FAILURES_PER_EMAIL,
                by_address: rules.PASSWORD_FAILURES_PER_ADDRESS,
            },
        )
        if not limited:
            # Read again under the lock: a reset or deactivation may be under way.
            session.refresh(account, with_for_update=True)
            if account.active and security.verify_password(account.password_hash, body.current):
                service.set_password(session, account, body.password)
                session.flush()
                token = service.start_session(session, account)
                role = account.role
            else:
                ratelimit.record(session, (by_email, by_address))
    if limited:
        raise ratelimit.too_many_attempts()
    if token is None:
        raise ApiError(401, "invalid_credentials", "Wrong password")
    _set_cookie(request, response, token, role)


# --- staff accounts --------------------------------------------------------------------


def _check_may_manage(principal: Principal, role: str) -> None:
    if not rules.may_manage(principal.role, role):
        raise ApiError(403, "forbidden", "Not allowed")


def _check_password(password: str) -> None:
    if not rules.password_long_enough(password):
        raise ApiError(
            422, "password_too_short", "The password is too short", min=rules.MIN_PASSWORD_LENGTH
        )


def _managed_account(session, principal: Principal, account_id: uuid.UUID) -> Account:
    account = session.get(Account, account_id, with_for_update=True)
    if account is None:
        raise ApiError(404, "account_not_found", "No such account")
    _check_may_manage(principal, account.role)
    return account


@router.get("/accounts")
def list_accounts(session: SessionDep, principal: Principal = Manager):
    accounts = session.scalars(
        select(Account)
        .where(Account.role.in_(rules.manageable_roles(principal.role)))
        .order_by(Account.name, Account.email)
    )
    return [_account_row(account) for account in accounts]


@router.post("/accounts", status_code=201)
def create_account(body: NewAccount, session: SessionDep, principal: Principal = Manager):
    _check_may_manage(principal, body.role)
    _check_password(body.password)
    email = rules.normalise_email(body.email)
    name = body.name.strip()
    checks = {"body.email": rules.is_email(email), "body.name": bool(name)}
    bad = [field for field, ok in checks.items() if not ok]
    if bad:
        raise ApiError(422, "invalid_request", "Invalid request", fields=bad)
    taken = ApiError(409, "email_taken", "A staff account with this email exists")
    if service.staff_by_email(session, email) is not None:
        raise taken
    account = Account(
        email=email,
        name=name,
        role=body.role,
        password_hash=security.hash_password(body.password),
        active=True,
        version=0,
    )
    session.add(account)
    try:
        session.flush()
    except IntegrityError:  # created by someone else a moment ago
        raise taken from None
    service.announce(session, account)
    return _account_row(account)


def _set_active(session, principal: Principal, account_id: uuid.UUID, active: bool) -> dict:
    account = _managed_account(session, principal, account_id)
    if not active:
        service.end_sessions(session, account.id)
    if account.active != active:
        account.active = active
        service.announce(session, account)
    return _account_row(account)


@router.post("/accounts/{account_id}/deactivate")
def deactivate_account(account_id: uuid.UUID, session: SessionDep, principal: Principal = Manager):
    return _set_active(session, principal, account_id, False)


@router.post("/accounts/{account_id}/activate")
def activate_account(account_id: uuid.UUID, session: SessionDep, principal: Principal = Manager):
    return _set_active(session, principal, account_id, True)


@router.post("/accounts/{account_id}/password", status_code=204)
def reset_password(
    account_id: uuid.UUID, body: NewPassword, session: SessionDep, principal: Principal = Manager
):
    account = _managed_account(session, principal, account_id)
    _check_password(body.password)
    service.set_password(session, account, body.password)


# --- the gateway's session check ---------------------------------------------------------


@router.get("/internal/auth", dependencies=Anyone)
def internal_auth(request: Request, response: Response, session: SessionDep):
    """Cookie in, `X-Internal-Token` out (empty for anonymous). Always 200.

    Authorised by the cookie, not by a service token: nginx `auth_request` calls it,
    and the gateway never routes /internal/ from outside.
    """
    cookie = request.cookies.get(SESSION_COOKIE)
    account = service.account_of_session(session, cookie) if cookie else None
    token = ""
    if account is not None:
        token = auth.issue_token(
            request.app.state.settings.internal_token_secret,
            sub=str(account.id),
            role=account.role,
            name=account.name,
            family_id=str(account.family_id) if account.family_id else None,
        )
    response.headers[auth.TOKEN_HEADER] = token
    return {}
