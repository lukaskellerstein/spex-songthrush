from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush.common import auth
from songthrush.common.db import get_db
from songthrush.common.fields import Email, Name
from songthrush.identity import accounts
from songthrush.identity.models import Account

router = APIRouter(prefix="/api/identity")

Password = Annotated[str, Field(max_length=200)]


class Login(BaseModel):
    email: Email
    password: Password


class LinkRequest(BaseModel):
    email: Email
    language: Literal["cs", "en"] = "cs"


class Redeem(BaseModel):
    token: str = Field(max_length=200)


class NewStaff(BaseModel):
    email: Email
    name: Name
    role: Literal["office", "teacher"]
    password: Password


class NewPassword(BaseModel):
    password: Password


class Me(BaseModel):
    id: str
    name: str
    role: str


class Staff(BaseModel):
    id: str
    email: str
    name: str
    role: str
    active: bool


def _sign_in(request: Request, response: Response, account: Account) -> Me:
    settings = request.app.state.settings
    principal = auth.Principal(account.id, account.role, account.name)
    response.set_cookie(
        auth.COOKIE,
        auth.sign(settings.session_secret, principal),
        max_age=auth.lifetime(account.role),
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
    )
    return Me(id=account.id, name=account.name, role=account.role)


@router.post("/login")
def login(body: Login, request: Request, response: Response, db: Session = Depends(get_db)) -> Me:
    account = accounts.check_login(db, body.email, body.password)
    if account is None:
        raise HTTPException(401, "wrong_email_or_password")
    return _sign_in(request, response, account)


@router.post("/logout", status_code=204)
def logout(response: Response) -> None:
    response.delete_cookie(auth.COOKIE)


@router.get("/me")
def me(principal: auth.Principal = Depends(auth.current)) -> Me:
    return Me(id=principal.id, name=principal.name, role=principal.role)


@router.get("/my/data")
def my_data(
    principal: auth.Principal = Depends(auth.require("parent")), db: Session = Depends(get_db)
) -> dict[str, str | bool]:
    account = db.get(Account, principal.id)
    if account is None:
        raise HTTPException(404, "not_found")
    return {key: getattr(account, key) for key in ("email", "name", "role", "active")}


@router.post("/parent-link", status_code=202)
def parent_link(body: LinkRequest, db: Session = Depends(get_db)) -> None:
    # The same answer whether or not the email is known.
    accounts.request_link(db, body.email, body.language)
    db.commit()


@router.post("/parent-link/redeem")
def redeem(body: Redeem, request: Request, response: Response, db: Session = Depends(get_db)) -> Me:
    account = accounts.redeem_link(db, body.token)
    db.commit()
    if account is None:
        raise HTTPException(401, "link_not_valid")
    return _sign_in(request, response, account)


def _view(account: Account) -> Staff:
    return Staff(
        id=account.id,
        email=account.email,
        name=account.name,
        role=account.role,
        active=account.active,
    )


def _managed(db: Session, account_id: str, actor: auth.Principal) -> Account:
    account = db.get(Account, account_id)
    if account is None:
        raise HTTPException(404, "not_found")
    if account.role not in accounts.MANAGES[actor.role]:
        raise HTTPException(403, "forbidden")
    return account


@router.get("/staff")
def list_staff(
    actor: auth.Principal = Depends(auth.require("office")), db: Session = Depends(get_db)
) -> list[Staff]:
    query = (
        select(Account).where(Account.role.in_(accounts.MANAGES[actor.role])).order_by(Account.name)
    )
    return [_view(account) for account in db.scalars(query)]


@router.post("/staff", status_code=201)
def create_staff(
    body: NewStaff,
    actor: auth.Principal = Depends(auth.require("office")),
    db: Session = Depends(get_db),
) -> Staff:
    if body.role not in accounts.MANAGES[actor.role]:
        raise HTTPException(403, "forbidden")
    try:
        account = accounts.create_staff(db, body.email, body.name, body.role, body.password)
    except accounts.AccountError as error:
        raise HTTPException(409 if error.code == "email_taken" else 422, error.code) from error
    db.commit()
    return _view(account)


@router.post("/staff/{account_id}/password", status_code=204)
def reset_password(
    account_id: str,
    body: NewPassword,
    actor: auth.Principal = Depends(auth.require("office")),
    db: Session = Depends(get_db),
) -> None:
    account = _managed(db, account_id, actor)
    try:
        accounts.set_password(db, account, body.password)
    except accounts.AccountError as error:
        raise HTTPException(422, error.code) from error
    db.commit()


@router.post("/staff/{account_id}/close", status_code=204)
def close_account(
    account_id: str,
    actor: auth.Principal = Depends(auth.require("office")),
    db: Session = Depends(get_db),
) -> None:
    accounts.close(db, _managed(db, account_id, actor))
    db.commit()
