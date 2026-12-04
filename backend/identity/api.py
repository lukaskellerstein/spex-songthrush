from typing import Any

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from common.auth import HEADER, Principal, make_token, require
from common.service import get_session
from identity import accounts
from identity.models import Account
from identity.personal import account_data

COOKIE = "st_session"
router = APIRouter()

# Who makes which accounts: the director makes office accounts, the office makes teachers.
MAKES = {"director": "office", "office": "teacher"}
staff_manager = require("director", "office")
signed_in = require()
parent_only = require("parent")


class Login(BaseModel):
    email: str
    password: str


class NewAccount(BaseModel):
    email: str
    name: str
    role: str
    password: str


class Change(BaseModel):
    active: bool


class AccountOut(BaseModel):
    id: str
    email: str
    name: str
    role: str
    active: bool
    language: str = "cs"


def out(account: Account) -> AccountOut:
    return AccountOut.model_validate(account, from_attributes=True)


@router.post("/login")
def login(
    body: Login, request: Request, response: Response, session: Session = Depends(get_session)
) -> AccountOut:
    result = accounts.sign_in(session, body.email, body.password)
    if result is None:
        raise HTTPException(401, "wrong_login")
    account, token = result
    session.commit()
    set_cookie(request, response, token)
    return out(account)


def set_cookie(request: Request, response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE,
        token,
        httponly=True,
        samesite="lax",
        secure=request.app.state.settings.cookie_secure,
        max_age=int(accounts.SESSION_LIFETIME.total_seconds()),
        path="/",
    )


class LinkRequest(BaseModel):
    email: str


class LinkUse(BaseModel):
    token: str


@router.post("/parent/link", status_code=202)
def ask_link(
    body: LinkRequest, request: Request, session: Session = Depends(get_session)
) -> dict[str, str]:
    """The answer is the same for a known and an unknown address."""
    accounts.send_link(session, body.email, request.app.state.settings.public_url)
    session.commit()
    return {"status": "sent_if_known"}


@router.post("/parent/enter")
def enter(
    body: LinkUse, request: Request, response: Response, session: Session = Depends(get_session)
) -> AccountOut:
    result = accounts.use_link(session, body.token)
    if result is None:
        raise HTTPException(401, "link_not_valid")
    account, token = result
    session.commit()
    set_cookie(request, response, token)
    return out(account)


@router.post("/logout", status_code=204)
def logout(
    response: Response,
    st_session: str | None = Cookie(default=None),
    session: Session = Depends(get_session),
) -> None:
    if st_session:
        accounts.end_session(session, st_session)
        session.commit()
    response.delete_cookie(COOKIE, path="/")


@router.get("/internal/verify", status_code=204)
def verify(
    request: Request,
    response: Response,
    st_session: str | None = Cookie(default=None),
    session: Session = Depends(get_session),
) -> None:
    """For the gateway only. Always 204; the token header is there only for a valid session."""
    account = accounts.account_for(session, st_session) if st_session else None
    if account:
        principal = Principal(account.id, account.role, account.email)
        response.headers[HEADER] = make_token(principal, request.app.state.settings.internal_secret)


@router.get("/me")
def me(
    principal: Principal = Depends(signed_in), session: Session = Depends(get_session)
) -> AccountOut:
    account = session.get(Account, principal.id)
    if account is None:
        raise HTTPException(401, "not_signed_in")
    return out(account)


@router.get("/my/data")
def my_data(
    principal: Principal = Depends(parent_only), session: Session = Depends(get_session)
) -> dict[str, Any]:
    return account_data(session, principal.id)


@router.get("/accounts")
def list_accounts(
    principal: Principal = Depends(staff_manager), session: Session = Depends(get_session)
) -> list[AccountOut]:
    query = select(Account).where(Account.role == MAKES[principal.role]).order_by(Account.name)
    return [out(a) for a in session.scalars(query)]


@router.post("/accounts", status_code=201)
def create(
    body: NewAccount,
    principal: Principal = Depends(staff_manager),
    session: Session = Depends(get_session),
) -> AccountOut:
    if body.role != MAKES[principal.role]:
        raise HTTPException(403, "not_allowed")
    try:
        account = accounts.create_account(
            session, body.email, body.name, body.role, body.password
        )
    except accounts.AccountError as error:
        raise HTTPException(422, error.code) from error
    session.commit()
    return out(account)


@router.patch("/accounts/{account_id}")
def change(
    account_id: str,
    body: Change,
    principal: Principal = Depends(staff_manager),
    session: Session = Depends(get_session),
) -> AccountOut:
    account = session.get(Account, account_id)
    if account is None:
        raise HTTPException(404, "not_found")
    if account.role != MAKES[principal.role]:
        raise HTTPException(403, "not_allowed")
    accounts.set_active(session, account, body.active)
    session.commit()
    return out(account)
