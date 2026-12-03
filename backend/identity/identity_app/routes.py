import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from st_common import auth, events
from st_common.auth import User, current_user, require
from st_common.config import base_url
from st_common.db import get_db
from st_common.errors import AppError, forbidden, not_found

from . import accounts
from .models import Account, LoginLink
from .passwords import check_password, hash_password

router = APIRouter()
DB = Depends(get_db, scope="function")

LINK_MINUTES = 30
LINKS_PER_HOUR = 5
MAX_ATTEMPTS = 5
LOCK_MINUTES = 15
# Who may create and change which accounts.
MANAGES = {"director": "office", "office": "teacher"}


class LinkRequest(BaseModel):
    email: str = Field(max_length=200)
    language: str = Field("cs", pattern="^(cs|en)$")


class LinkToken(BaseModel):
    token: str = Field(max_length=200)


class Login(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


class NewAccount(BaseModel):
    email: str = Field(max_length=200)
    name: str = Field(min_length=1, max_length=200)
    role: str = Field(pattern="^(office|teacher)$")
    password: str = Field(max_length=200)


class AccountChange(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    active: bool | None = None
    password: str | None = Field(None, max_length=200)


class PasswordChange(BaseModel):
    old: str = Field(max_length=200)
    new: str = Field(max_length=200)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _user(account: Account) -> User:
    return User(account.id, account.role, account.name, account.family_id, account.language)


def _me(user: User) -> dict:
    return {"id": user.id, "role": user.role, "name": user.name,
            "family_id": user.family_id, "language": user.language}


@router.post("/auth/link")
def request_link(body: LinkRequest, db: Session = DB) -> dict:
    """Email a one-time sign-in link. The answer never says whether the address is known."""
    account = db.scalar(select(Account).where(
        Account.email == body.email.strip().lower(), Account.is_parent, Account.active))
    if account:
        recent = db.scalar(select(func.count()).select_from(LoginLink).where(
            LoginLink.account_id == account.id,
            LoginLink.created_at > datetime.now(UTC) - timedelta(hours=1)))
        if recent < LINKS_PER_HOUR:
            token = secrets.token_urlsafe(32)
            db.add(LoginLink(account_id=account.id, token_hash=_token_hash(token),
                             expires_at=datetime.now(UTC) + timedelta(minutes=LINK_MINUTES)))
            events.publish(db, "identity.signin_link.requested", {
                "family_id": account.family_id, "email": account.email, "name": account.name,
                "language": body.language, "minutes": LINK_MINUTES,
                "link": f"{base_url()}/signin/verify#{token}",
            })
    return {"sent": True}


@router.post("/auth/link/verify")
def verify_link(body: LinkToken, response: Response, db: Session = DB) -> dict:
    link = db.scalar(select(LoginLink).where(LoginLink.token_hash == _token_hash(body.token)).with_for_update())
    if not link or link.used_at or link.expires_at < datetime.now(UTC):
        raise AppError("link_invalid", 401)
    account = db.get(Account, link.account_id)
    if not account.active:
        raise AppError("link_invalid", 401)
    link.used_at = datetime.now(UTC)
    user = _user(account)
    auth.issue(response, user)
    return _me(user)


@router.post("/auth/login")
def login(body: Login, response: Response, db: Session = DB) -> dict:
    account = db.scalar(select(Account).where(
        Account.email == body.email.strip().lower(), Account.is_parent.is_(False)).with_for_update())
    if account and account.locked_until and account.locked_until > datetime.now(UTC):
        raise AppError("too_many_attempts", 429, minutes=LOCK_MINUTES)
    if not account or not account.active or not check_password(body.password, account.password_hash):
        if account:
            account.failed_attempts += 1
            if account.failed_attempts >= MAX_ATTEMPTS:
                account.locked_until = datetime.now(UTC) + timedelta(minutes=LOCK_MINUTES)
                account.failed_attempts = 0
            db.commit()  # keep the count although the request fails
        raise AppError("wrong_login", 401)
    account.failed_attempts, account.locked_until = 0, None
    user = _user(account)
    auth.issue(response, user)
    return _me(user)


@router.post("/auth/logout")
def logout(response: Response) -> dict:
    response.delete_cookie(auth.COOKIE, path="/")
    return {}


@router.get("/me")
def me(user: User = Depends(current_user)) -> dict:
    return _me(user)


@router.post("/me/password")
def change_password(body: PasswordChange, user: User = Depends(require("teacher", "office", "director")),
                    db: Session = DB) -> dict:
    account = db.get(Account, user.id)
    if not check_password(body.old, account.password_hash):
        raise AppError("wrong_password", 422)
    account.password_hash = hash_password(body.new)
    return {}


def _view(account: Account) -> dict:
    return {"id": account.id, "email": account.email, "name": account.name,
            "role": account.role, "active": account.active}


@router.get("/accounts")
def list_accounts(user: User = Depends(require("office", "director")), db: Session = DB) -> list:
    roles = ["office", "teacher"] if user.role == "director" else ["teacher"]
    rows = db.scalars(select(Account).where(Account.role.in_(roles)).order_by(Account.role, Account.name))
    return [_view(a) for a in rows]


@router.post("/accounts")
def create_account(body: NewAccount, user: User = Depends(require("office", "director")),
                   db: Session = DB) -> dict:
    if MANAGES[user.role] != body.role:
        raise forbidden()
    return _view(accounts.create_staff(db, body.email, body.name, body.role, body.password))


@router.patch("/accounts/{account_id}")
def change_account(account_id: str, body: AccountChange,
                   user: User = Depends(require("office", "director")), db: Session = DB) -> dict:
    account = db.get(Account, account_id)
    if not account:
        raise not_found("account")
    if MANAGES[user.role] != account.role:
        raise forbidden()
    if body.name:
        account.name = body.name.strip()
    if body.password:
        account.password_hash = hash_password(body.password)
        account.failed_attempts, account.locked_until = 0, None
    if body.active is not None and body.active != account.active:
        accounts.set_active(db, account, body.active)
    else:
        accounts.announce(db, account)
    return _view(account)


@router.get("/export/me")
def export_me(user: User = Depends(require("parent")), db: Session = DB) -> dict:
    account = db.get(Account, user.id)
    links = db.scalars(select(LoginLink).where(LoginLink.account_id == account.id))
    return {
        "account": {"email": account.email, "name": account.name, "language": account.language},
        "sign_in_links_requested": [
            {"at": link.created_at.isoformat(), "used": link.used_at.isoformat() if link.used_at else None}
            for link in links
        ],
    }
