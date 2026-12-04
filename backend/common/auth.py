"""Who is calling.

The gateway asks identity about the session cookie and passes a short signed token to the
service in the X-Auth-Token header. Every service checks the signature and the role.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass

import jwt
from fastapi import Header, HTTPException, Request

ROLES = ("director", "office", "teacher", "parent")
HEADER = "X-Auth-Token"


@dataclass(frozen=True)
class Principal:
    id: str
    role: str
    email: str


def make_token(principal: Principal, secret: str, ttl: int = 60) -> str:
    claims = {
        "sub": principal.id,
        "role": principal.role,
        "email": principal.email,
        "exp": int(time.time()) + ttl,
    }
    return jwt.encode(claims, secret, algorithm="HS256")


def require(*roles: str) -> Callable[..., Principal]:
    """Dependency: the caller must be signed in and, if roles are given, have one of them."""

    def dependency(
        request: Request, token: str | None = Header(default=None, alias=HEADER)
    ) -> Principal:
        if not token:
            raise HTTPException(401, "not_signed_in")
        try:
            claims = jwt.decode(
                token,
                request.app.state.settings.internal_secret,
                algorithms=["HS256"],
                options={"require": ["exp", "sub"]},
            )
        except jwt.InvalidTokenError as error:
            raise HTTPException(401, "not_signed_in") from error
        principal = Principal(claims["sub"], claims["role"], claims["email"])
        if roles and principal.role not in roles:
            raise HTTPException(403, "not_allowed")
        return principal

    return dependency
