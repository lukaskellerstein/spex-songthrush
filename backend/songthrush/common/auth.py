"""The signed session cookie that every service checks.

Guard an endpoint with `Depends(require("office"))`. The director passes wherever the
office does.
"""

import base64
import hashlib
import hmac
import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from songthrush.common import clock
from songthrush.common.db import get_db
from songthrush.common.models import RevokedSessions

COOKIE = "songthrush_session"
SESSIONS_REVOKED = "songthrush.identity.sessions_revoked"
STAFF_SECONDS = 12 * 3600
PARENT_SECONDS = 30 * 24 * 3600
ROLES = ("director", "office", "teacher", "parent")


@dataclass(frozen=True)
class Principal:
    id: str
    role: str
    name: str


def lifetime(role: str) -> int:
    return PARENT_SECONDS if role == "parent" else STAFF_SECONDS


def _signature(secret: str, payload: str) -> str:
    return hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()


def sign(secret: str, principal: Principal) -> str:
    issued = clock.now()
    claims = {
        "sub": principal.id,
        "role": principal.role,
        "name": principal.name,
        "iat": issued,
        "exp": issued + lifetime(principal.role),
    }
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode()
    return f"{payload}.{_signature(secret, payload)}"


def _claims(secret: str, token: str) -> dict[str, Any] | None:
    payload, _, signature = token.partition(".")
    if not hmac.compare_digest(signature.encode(), _signature(secret, payload).encode()):
        return None
    claims = json.loads(base64.urlsafe_b64decode(payload))
    return claims if claims["exp"] > clock.now() else None


def current(request: Request, db: Session = Depends(get_db)) -> Principal:
    claims = _claims(request.app.state.settings.session_secret, request.cookies.get(COOKIE, ""))
    if claims is None:
        raise HTTPException(401, "not_signed_in")
    revoked = db.get(RevokedSessions, claims["sub"])
    if revoked and claims["iat"] <= revoked.revoked_before:
        raise HTTPException(401, "not_signed_in")
    return Principal(claims["sub"], claims["role"], claims["name"])


def require(*roles: str) -> Callable[..., Principal]:
    allowed = set(roles)
    if "office" in allowed:
        allowed.add("director")

    def check(principal: Principal = Depends(current)) -> Principal:
        if principal.role not in allowed:
            raise HTTPException(403, "forbidden")
        return principal

    return check


def revoke(db: Session, account_id: str, before: float) -> None:
    row = db.get(RevokedSessions, account_id)
    if row is None:
        db.add(RevokedSessions(account_id=account_id, revoked_before=before))
    else:
        row.revoked_before = max(row.revoked_before, before)


def on_sessions_revoked(db: Session, event_id: str, data: dict[str, Any]) -> None:
    revoke(db, data["account_id"], data["before"])
