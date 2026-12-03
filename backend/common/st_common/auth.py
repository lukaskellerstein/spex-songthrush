"""Signed session tokens. Identity issues them; every service checks them on its own."""
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import auth_secret, base_url
from .db import get_db, table
from .errors import AppError, forbidden

COOKIE = "st_session"
STAFF_HOURS = 12
PARENT_HOURS = 14 * 24


@dataclass(frozen=True)
class User:
    id: str
    role: str  # parent | teacher | office | director
    name: str
    family_id: str | None = None
    language: str = "cs"

    @property
    def is_office(self) -> bool:
        return self.role in ("office", "director")


def issue(response: Response, user: User) -> None:
    hours = PARENT_HOURS if user.role == "parent" else STAFF_HOURS
    token = jwt.encode(
        {
            "sub": user.id, "role": user.role, "name": user.name, "family_id": user.family_id,
            "lang": user.language, "exp": datetime.now(UTC) + timedelta(hours=hours),
        },
        auth_secret(), algorithm="HS256",
    )
    response.set_cookie(
        COOKIE, token, max_age=hours * 3600, httponly=True, samesite="lax", path="/",
        secure=base_url().startswith("https://"),
    )


def current_user(request: Request, db: Session = Depends(get_db, scope="function")) -> User:
    token = request.cookies.get(COOKIE)
    if not token:
        raise AppError("not_signed_in", 401)
    try:
        claims = jwt.decode(token, auth_secret(), algorithms=["HS256"], options={"require": ["exp", "sub"]})
    except jwt.PyJWTError:
        raise AppError("not_signed_in", 401) from None
    revoked = table("revoked_accounts")
    if db.execute(select(revoked).where(revoked.c.account_id == claims["sub"])).first():
        raise AppError("not_signed_in", 401)
    return User(claims["sub"], claims["role"], claims["name"], claims.get("family_id"), claims.get("lang", "cs"))


def require(*roles: str):
    def check(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise forbidden()
        return user

    return check


parent_only = require("parent")
office_only = require("office", "director")
director_only = require("director")
teacher_only = require("teacher")
staff_only = require("teacher", "office", "director")
