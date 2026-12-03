"""Who is calling. The gateway sets these headers after asking identity and
removes any that a client sends; services are not reachable from outside."""
from dataclasses import dataclass

from fastapi import Depends, Request

from .errors import ApiError

STAFF = ("office", "director")


@dataclass(frozen=True)
class Principal:
    user_id: str | None
    role: str | None
    family_id: str | None


def principal(request: Request) -> Principal:
    h = request.headers
    return Principal(h.get("x-user-id") or None, h.get("x-role") or None, h.get("x-family-id") or None)


def require(*roles: str):
    def check(who: Principal = Depends(principal)) -> Principal:
        if who.user_id is None:
            raise ApiError("not_signed_in", 401)
        if who.role not in roles:
            raise ApiError("not_allowed", 403)
        if who.role == "parent" and not who.family_id:
            raise ApiError("not_allowed", 403)
        return who

    return check


staff = require(*STAFF)
director = require("director")
parent = require("parent")
teacher = require("teacher")
signed_in = require("parent", "teacher", "office", "director")
