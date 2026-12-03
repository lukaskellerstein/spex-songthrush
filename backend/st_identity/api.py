import os
from typing import Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, select

from st_common.app import Db
from st_common.errors import ApiError, not_found

from . import service
from .models import Account, Token

COOKIE = "st_session"
router = APIRouter(prefix="/api/identity")
internal = APIRouter()
# Who makes which account (create), and who may change it afterwards.
CREATES = {"office": ("director",), "teacher": ("office",)}
MANAGES = {"office": ("director",), "teacher": ("office", "director")}


def current(request: Request, s: Db) -> Account:
    a = service.account_for(s, request.cookies.get(COOKIE))
    if a is None:
        raise ApiError("not_signed_in", 401)
    return a


def staff(me: Account = Depends(current)) -> Account:
    if me.role not in ("office", "director"):
        raise ApiError("not_allowed", 403)
    return me


def _start(s, response: Response, a: Account) -> dict:
    token, seconds = service.new_session(s, a)
    response.set_cookie(COOKIE, token, max_age=seconds, httponly=True, samesite="lax",
                        secure=os.environ.get("COOKIE_SECURE") == "1")
    return service.public(a)


class Login(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


class Email(BaseModel):
    email: str = Field(max_length=200)


class Consume(BaseModel):
    token: str = Field(max_length=100)


class NewAccount(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    name: str = Field(min_length=1, max_length=200)
    role: Literal["office", "teacher"]
    password: str = Field(max_length=200)


class Change(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    active: bool | None = None
    password: str | None = Field(None, max_length=200)


class Passwords(BaseModel):
    old: str = Field(max_length=200)
    new: str = Field(max_length=200)


@router.post("/login")
def login(body: Login, response: Response, s: Db):
    a = service.login(s, body.email, body.password)
    if a is None:
        # Returned, not raised: the failure count must be committed.
        response.status_code = 401
        return {"code": "wrong_password", "params": {}}
    return _start(s, response, a)


@router.post("/link")
def link(body: Email, s: Db):
    service.request_link(s, body.email, os.environ.get("PUBLIC_URL", "http://localhost:8080"))
    return {"sent": True}


@router.post("/link/consume")
def consume(body: Consume, response: Response, s: Db):
    a = service.account_for(s, body.token, kind="link")
    if a is None:
        raise ApiError("link_invalid", 401)
    service.end_token(s, body.token)
    return _start(s, response, a)


@router.post("/logout")
def logout(request: Request, response: Response, s: Db):
    if token := request.cookies.get(COOKIE):
        service.end_token(s, token)
    response.delete_cookie(COOKIE)
    return {}


@router.get("/me")
def me(who: Account = Depends(current)):
    return service.public(who)


@router.get("/accounts")
def accounts(s: Db, who: Account = Depends(staff)):
    rows = s.scalars(select(Account).where(Account.is_parent.is_(False)).order_by(Account.role, Account.name))
    return [service.public(a) for a in rows]


@router.post("/accounts")
def create(body: NewAccount, s: Db, who: Account = Depends(staff)):
    if who.role not in CREATES[body.role]:
        raise ApiError("not_allowed", 403)
    return service.public(service.create_staff(s, body.email, body.name, body.role, body.password))


@router.patch("/accounts/{account_id}")
def change(account_id: str, body: Change, s: Db, who: Account = Depends(staff)):
    a = s.get(Account, account_id)
    if a is None or a.is_parent:
        raise not_found()
    if who.role not in MANAGES.get(a.role, ()):
        raise ApiError("not_allowed", 403)
    if body.password is not None:
        if len(body.password) < service.MIN_PASSWORD:
            raise ApiError("password_short", min=service.MIN_PASSWORD)
        a.password_hash, a.locked_until = service.hash_password(body.password), None
    if body.name is not None:
        a.name = body.name
    if body.active is not None:
        a.active = body.active
    if body.password is not None or body.active is False:
        s.execute(delete(Token).where(Token.account_id == a.id))
    service._announce(s, a)
    return service.public(a)


@router.post("/password")
def password(body: Passwords, s: Db, who: Account = Depends(current)):
    if who.is_parent or not service.check_password(body.old, who.password_hash):
        raise ApiError("wrong_password", 400)
    if len(body.new) < service.MIN_PASSWORD:
        raise ApiError("password_short", min=service.MIN_PASSWORD)
    who.password_hash = service.hash_password(body.new)
    return {}


@router.get("/export")
def export(who: Account = Depends(current)):
    return {"account": service.public(who)}


@internal.get("/internal/session")
def session(request: Request, response: Response, s: Db):
    """For the gateway only (not routed from outside)."""
    a = service.account_for(s, request.cookies.get(COOKIE))
    if a:
        response.headers["X-User-Id"] = a.id
        response.headers["X-Role"] = a.role
        response.headers["X-Family-Id"] = a.family_id or ""
    return {}
