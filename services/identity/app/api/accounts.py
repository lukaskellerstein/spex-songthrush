"""Staff accounts: the director makes office accounts, the office makes teachers (FR-004)."""

import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app.api.auth import public
from app.db.models import Account, LoginSession
from app.domain import security
from common.api import Email, Language, Name, Tx, get_or_404
from common.auth import Identity, require
from common.web import ApiError, conflict

router = APIRouter()


class NewAccount(BaseModel):
    email: Email
    name: Name
    role: Literal["office", "teacher"]
    password: str = Field(min_length=security.MIN_PASSWORD, max_length=200)
    language: Language = "cs"
    teacher_id: uuid.UUID | None = None


class NewPassword(BaseModel):
    password: str = Field(min_length=security.MIN_PASSWORD, max_length=200)


def manageable(identity: Identity) -> tuple[str, ...]:
    return ("office", "teacher") if identity.role == "director" else ("teacher",)


def target(session: Tx, ident: uuid.UUID, identity: Identity) -> Account:
    account = get_or_404(session, Account, ident)
    if account.role not in manageable(identity):
        raise ApiError(403, "forbidden")
    return account


@router.get("/accounts")
def accounts(session: Tx, identity: Identity = Depends(require("office"))) -> list[dict[str, Any]]:
    query = select(Account).where(Account.role.in_(manageable(identity))).order_by(Account.name)
    return [public(a) | {"disabled": a.disabled} for a in session.scalars(query)]


@router.post("/accounts", status_code=201)
def create(
    body: NewAccount, session: Tx, identity: Identity = Depends(require("office"))
) -> dict[str, Any]:
    if body.role not in manageable(identity):
        raise ApiError(403, "forbidden")
    if body.role == "teacher" and body.teacher_id is None:
        raise ApiError(400, "invalid_input", fields=["teacher_id"])
    if session.scalar(select(Account).where(Account.kind == "staff", Account.email == body.email)):
        raise conflict("email_in_use")
    account = Account(
        kind="staff",
        email=body.email,
        name=body.name,
        role=body.role,
        language=body.language,
        password_hash=security.hash_password(body.password),
        teacher_id=body.teacher_id if body.role == "teacher" else None,
    )
    session.add(account)
    session.flush()
    return public(account)


@router.post("/accounts/{ident}/password")
def reset_password(
    ident: uuid.UUID,
    body: NewPassword,
    session: Tx,
    identity: Identity = Depends(require("office")),
) -> dict[str, bool]:
    account = target(session, ident, identity)
    account.password_hash = security.hash_password(body.password)
    session.execute(delete(LoginSession).where(LoginSession.account_id == account.id))
    return {"changed": True}


@router.post("/accounts/{ident}/{action}")
def enable_or_disable(
    ident: uuid.UUID,
    action: Literal["disable", "enable"],
    session: Tx,
    identity: Identity = Depends(require("office")),
) -> dict[str, bool]:
    account = target(session, ident, identity)
    account.disabled = action == "disable"
    if account.disabled:
        session.execute(delete(LoginSession).where(LoginSession.account_id == account.id))
    return {"disabled": account.disabled}
