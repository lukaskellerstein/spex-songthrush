"""Internal tokens and the access declaration every endpoint carries (AD-3).

An endpoint declares exactly who may call it with one of:
`require(*roles)`, `require_service`, or `public`.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass

import jwt
from fastapi import Request

from . import clock
from .errors import ApiError

ROLES = ("parent", "office", "director", "teacher")
SERVICE_ROLE = "service"
TOKEN_HEADER = "X-Internal-Token"
TOKEN_TTL_SECONDS = 60
ACCESS_MARK = "_songthrush_access"


@dataclass(frozen=True)
class Principal:
    id: uuid.UUID
    role: str
    name: str
    family_id: uuid.UUID | None = None


def issue_token(
    secret: str,
    *,
    sub: str,
    role: str,
    name: str,
    family_id: str | None = None,
    ttl: int = TOKEN_TTL_SECONDS,
) -> str:
    issued = int(clock.now().timestamp())
    claims = {"sub": sub, "role": role, "name": name, "iat": issued, "exp": issued + ttl}
    if family_id is not None:
        claims["family_id"] = family_id
    return jwt.encode(claims, secret, algorithm="HS256")


def verify_token(secret: str, token: str) -> dict | None:
    """The claims of a valid, unexpired token that lives at most 60 s, else None."""
    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=["HS256"],
            # Times are checked below against our own clock.
            options={
                "require": ["sub", "role", "iat", "exp"],
                "verify_exp": False,
                "verify_iat": False,
            },
        )
        expires, issued = int(claims["exp"]), int(claims["iat"])
    except (jwt.InvalidTokenError, ValueError, TypeError):
        return None
    if clock.now().timestamp() >= expires or expires - issued > TOKEN_TTL_SECONDS:
        return None
    return claims


def _claims(request: Request) -> dict:
    token = request.headers.get(TOKEN_HEADER)
    claims = (
        verify_token(request.app.state.settings.internal_token_secret, token) if token else None
    )
    if claims is None:
        raise ApiError(401, "not_signed_in", "Not signed in")
    return claims


def _forbidden() -> ApiError:
    return ApiError(403, "forbidden", "Not allowed")


def _declare(function: Callable, access: tuple) -> Callable:
    setattr(function, ACCESS_MARK, access)
    return function


def require(*roles: str) -> Callable[[Request], Principal]:
    """Signed-in users with one of `roles`. `office` also admits the director."""
    if not roles or set(roles) - set(ROLES):
        raise ValueError(f"require() needs roles out of {ROLES}, got {roles}")
    allowed = set(roles)
    if "office" in allowed:
        allowed.add("director")

    def signed_in(request: Request) -> Principal:
        claims = _claims(request)
        if claims["role"] not in allowed:
            raise _forbidden()
        family_id = claims.get("family_id")
        return Principal(
            id=uuid.UUID(claims["sub"]),
            role=claims["role"],
            name=claims.get("name", ""),
            family_id=uuid.UUID(family_id) if family_id else None,
        )

    return _declare(signed_in, ("roles", tuple(sorted(allowed))))


def require_service(request: Request) -> str:
    """Another service (`ServiceClient`); returns its name."""
    claims = _claims(request)
    if claims["role"] != SERVICE_ROLE:
        raise _forbidden()
    return claims["sub"]


def public() -> None:
    """Anyone, signed in or not. List public endpoints deliberately."""


_declare(require_service, ("service",))
_declare(public, ("public",))
