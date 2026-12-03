import hashlib
import hmac
import os
import secrets
import uuid
from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from st_common import clock
from st_common.errors import ApiError
from st_common.events import emit

from .models import Account, Token

LINK_MINUTES = 30
SESSION_HOURS = {"parent": 30 * 24}
STAFF_HOURS = 12
MIN_PASSWORD = 10


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    key = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}${key.hex()}"


def check_password(password: str, stored: str | None) -> bool:
    if not stored:
        hash_password(password)  # same time spent for unknown accounts
        return False
    salt, key = stored.split("$")
    got = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    return hmac.compare_digest(got.hex(), key)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def public(a: Account) -> dict:
    return {"id": a.id, "email": a.email, "name": a.name, "role": a.role, "family_id": a.family_id,
            "language": a.language, "active": a.active}


def _announce(s: Session, a: Account) -> None:
    emit(s, "account.saved", {"id": a.id, "role": a.role, "email": a.email, "name": a.name, "active": a.active})


def create_staff(s: Session, email: str, name: str, role: str, password: str, id: str | None = None) -> Account:
    email = email.strip().lower()
    if len(password) < MIN_PASSWORD:
        raise ApiError("password_short", min=MIN_PASSWORD)
    if s.scalar(select(Account).where(Account.email == email, Account.is_parent.is_(False))):
        raise ApiError("email_taken", 409)
    a = Account(id=id or str(uuid.uuid4()), email=email, name=name.strip(), role=role, is_parent=False,
                password_hash=hash_password(password))
    s.add(a)
    s.flush()
    _announce(s, a)
    return a


def create_director(s: Session, email: str, name: str, password: str) -> Account:
    if s.scalar(select(func.count()).select_from(Account).where(Account.role == "director")):
        raise ApiError("director_exists", 409)
    return create_staff(s, email, name, "director", password)


def new_token(s: Session, account: Account, kind: str, lifetime: timedelta) -> str:
    token = secrets.token_urlsafe(32)
    s.add(Token(hash=_hash(token), kind=kind, account_id=account.id, expires_at=clock.now() + lifetime))
    return token


def new_session(s: Session, a: Account) -> tuple[str, int]:
    hours = SESSION_HOURS.get(a.role, STAFF_HOURS)
    return new_token(s, a, "session", timedelta(hours=hours)), hours * 3600


def account_for(s: Session, token: str | None, kind: str = "session") -> Account | None:
    if not token:
        return None
    row = s.get(Token, _hash(token), with_for_update=kind == "link")
    if row is None or row.kind != kind or row.expires_at < clock.now():
        return None
    a = s.get(Account, row.account_id)
    return a if a and a.active else None


def end_token(s: Session, token: str) -> None:
    s.execute(delete(Token).where(Token.hash == _hash(token)))


def login(s: Session, email: str, password: str) -> Account | None:
    """None = refused. Raising would roll back the failure counter."""
    a = s.scalar(select(Account).where(Account.email == email.strip().lower(), Account.is_parent.is_(False))
                 .with_for_update())
    if a and a.locked_until and a.locked_until > clock.now():
        raise ApiError("too_many_attempts", 429)
    if not check_password(password, a.password_hash if a else None) or not a.active:
        if a:
            a.failed_logins += 1
            if a.failed_logins >= 5:
                a.failed_logins, a.locked_until = 0, clock.now() + timedelta(minutes=15)
        return None
    a.failed_logins, a.locked_until = 0, None
    return a


def request_link(s: Session, email: str, public_url: str) -> None:
    a = s.scalar(select(Account).where(Account.email == email.strip().lower(), Account.is_parent.is_(True),
                                       Account.active.is_(True)).with_for_update())
    if a is None:
        return
    s.execute(delete(Token).where(Token.expires_at < clock.now()))
    waiting = s.scalar(select(func.count()).select_from(Token)
                       .where(Token.account_id == a.id, Token.kind == "link"))
    if waiting >= 5:
        return
    token = new_token(s, a, "link", timedelta(minutes=LINK_MINUTES))
    emit(s, "signin.link_requested", {"family_id": a.family_id, "email": a.email, "language": a.language,
                                      "link": f"{public_url}/signin/{token}"})
