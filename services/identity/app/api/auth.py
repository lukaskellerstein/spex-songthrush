import uuid
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app.db.links import send_link
from app.db.models import Account, FailedAttempt, LoginSession, SignInLink
from app.domain import security
from common import auth, clock
from common.api import Email, Language, Tx, get_or_404
from common.auth import Identity, current_identity
from common.web import ApiError

COOKIE = "songthrush_session"
router = APIRouter()


class LinkRequest(BaseModel):
    email: Email
    language: Language | None = None


class LinkUse(BaseModel):
    token: str = Field(max_length=200)


class PasswordSignIn(BaseModel):
    email: Email
    password: str = Field(max_length=200)


class Me(BaseModel):
    language: Language | None = None
    current_password: str | None = None
    new_password: str | None = Field(None, min_length=security.MIN_PASSWORD, max_length=200)


def public(account: Account) -> dict[str, Any]:
    return {
        "id": account.id,
        "email": account.email,
        "name": account.name,
        "role": account.role,
        "language": account.language,
        "family_id": account.family_id,
        "teacher_id": account.teacher_id,
    }


def start_session(session: Tx, request: Request, response: Response, account: Account) -> None:
    token = security.new_token()
    lifetime = security.SESSION_LIFETIME[account.kind]
    session.add(
        LoginSession(
            token_hash=security.token_hash(token),
            account_id=account.id,
            expires_at=clock.now() + lifetime,
        )
    )
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(lifetime.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=request.app.state.settings.public_url.startswith("https://"),
    )


def _parent_of(session: Tx, found: dict[str, Any]) -> Account:
    """The parent's account for a proven address; the school's family event may come later."""
    account = session.scalar(
        select(Account).where(Account.kind == "parent", Account.email == found["email"])
    )
    if account is None:
        account = Account(
            kind="parent",
            role="parent",
            email=found["email"],
            name=found["name"],
            language=found["language"],
            family_id=uuid.UUID(found["family_id"]),
        )
        session.add(account)
        session.flush()
    return account


@router.post("/sign-in/link", status_code=202)
def request_link(body: LinkRequest, request: Request, session: Tx) -> dict[str, bool]:
    """The answer is the same whether or not the address has an account."""
    account = session.scalar(
        select(Account).where(
            Account.kind == "parent", Account.email == body.email, Account.disabled.is_(False)
        )
    )
    if account:
        send_link(
            session,
            request.app.state.settings.public_url,
            account.email,
            body.language or account.language,
            account_id=account.id,
        )
    return {"accepted": True}


@router.post("/sign-in/link/use")
def use_link(body: LinkUse, request: Request, response: Response, session: Tx) -> dict[str, Any]:
    link = session.get(SignInLink, security.token_hash(body.token), with_for_update=True)
    if link is None or link.used_at is not None or link.expires_at <= clock.now():
        raise ApiError(401, "link_not_valid")
    link.used_at = clock.now()
    hook = request.app.state.application_link_used
    if link.application_id and hook:
        hook(session, link.application_id)
        return {"application_confirmed": True}
    account: Account | None
    extra: dict[str, Any] = {}
    if link.signup_id:
        # No answer undoes the whole request, so the link still works later.
        found = request.app.state.bus.request(
            "school", "confirm_signup", {"signup_id": str(link.signup_id)}
        )
        account = _parent_of(session, found)
        extra = {"summer_course_id": found["course_id"]}
    else:
        account = session.get(Account, link.account_id) if link.account_id else None
    if account is None or account.disabled:
        raise ApiError(401, "link_not_valid")
    start_session(session, request, response, account)
    return public(account) | extra


@router.post("/sign-in/password")
def password_sign_in(body: PasswordSignIn, request: Request, response: Response) -> dict[str, Any]:
    # Its own transactions: a failed attempt must stay recorded when we answer with an error.
    db = request.app.state.db
    with db.transaction() as session:
        since = clock.now() - security.ATTEMPT_WINDOW
        failures = list(
            session.scalars(
                select(FailedAttempt.at).where(
                    FailedAttempt.email == body.email, FailedAttempt.at > since
                )
            )
        )
        until = security.blocked_until(failures)
        if until and until > clock.now():
            seconds = int((until - clock.now()).total_seconds()) + 1
            raise ApiError(429, "too_many_attempts", seconds=seconds)
        account = session.scalar(
            select(Account).where(Account.kind == "staff", Account.email == body.email)
        )
        usable = account if account and not account.disabled else None
        correct = security.password_matches(usable.password_hash if usable else None, body.password)
        if usable and correct:
            session.execute(delete(FailedAttempt).where(FailedAttempt.email == body.email))
            start_session(session, request, response, usable)
            return public(usable)
        session.add(FailedAttempt(email=body.email, at=clock.now()))
    raise ApiError(401, "wrong_credentials")


@router.post("/sign-out")
def sign_out(request: Request, response: Response, session: Tx) -> dict[str, bool]:
    token = request.cookies.get(COOKIE)
    if token:
        session.execute(
            delete(LoginSession).where(LoginSession.token_hash == security.token_hash(token))
        )
    response.delete_cookie(COOKIE)
    return {"signed_out": True}


@router.get("/me")
def me(session: Tx, identity: Identity = Depends(current_identity)) -> dict[str, Any]:
    return public(get_or_404(session, Account, identity.account_id))  # type: ignore[arg-type]


@router.patch("/me")
def change_me(
    body: Me, request: Request, session: Tx, identity: Identity = Depends(current_identity)
) -> dict[str, Any]:
    account = get_or_404(session, Account, identity.account_id)  # type: ignore[arg-type]
    if body.language:
        account.language = body.language
    if body.new_password:
        if account.kind != "staff" or not security.password_matches(
            account.password_hash, body.current_password or ""
        ):
            raise ApiError(403, "wrong_credentials")
        account.password_hash = security.hash_password(body.new_password)
        current = security.token_hash(request.cookies.get(COOKIE, ""))
        session.execute(
            delete(LoginSession).where(
                LoginSession.account_id == account.id, LoginSession.token_hash != current
            )
        )
    return public(account)


@router.get("/internal/authorize")
def authorize(request: Request, response: Response, session: Tx) -> dict[str, bool]:
    """Asked by the gateway for every request. No session simply means no identity header."""
    token = request.cookies.get(COOKIE)
    if not token:
        return {"signed_in": False}
    found = session.get(LoginSession, security.token_hash(token))
    if found is None or found.expires_at <= clock.now():
        return {"signed_in": False}
    account = session.get(Account, found.account_id)
    if account is None or account.disabled:
        return {"signed_in": False}
    identity = Identity(
        account_id=str(account.id),
        role=account.role,
        family_id=str(account.family_id) if account.family_id else None,
        teacher_id=str(account.teacher_id) if account.teacher_id else None,
        language=account.language,
    )
    response.headers[auth.HEADER] = auth.sign(identity, request.app.state.private_key)
    return {"signed_in": True}
