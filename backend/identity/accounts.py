"""Rules for accounts and sessions, used by the API and the setup command."""

import hashlib
import secrets
from datetime import UTC, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from common import clock
from common.events import publish
from identity.models import Account, LoginSession

MIN_PASSWORD = 10
SESSION_LIFETIME = timedelta(hours=12)
_hasher = PasswordHasher()
# Checked when there is no account, so both cases take about the same time.
_dummy_hash = _hasher.hash("no such account")


class AccountError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def normal_email(email: str) -> str:
    return email.strip().lower()


def hash_password(password: str) -> str:
    if len(password) < MIN_PASSWORD:
        raise AccountError("password_too_short")
    return _hasher.hash(password)


def announce(session: Session, account: Account, type_: str) -> None:
    publish(
        session,
        type_,
        {
            "id": account.id,
            "email": account.email,
            "name": account.name,
            "role": account.role,
            "active": account.active,
            "language": account.language,
        },
    )


def create_account(session: Session, email: str, name: str, role: str, password: str) -> Account:
    email = normal_email(email)
    name = name.strip()
    if "@" not in email or not name:
        raise AccountError("invalid_account")
    if session.scalar(select(Account).where(Account.email == email)):
        raise AccountError("email_taken")
    account = Account(email=email, name=name, role=role, password_hash=hash_password(password))
    session.add(account)
    session.flush()
    announce(session, account, "account.created")
    return account


def create_first_director(session: Session, email: str, name: str, password: str) -> Account:
    if session.scalar(select(Account).where(Account.role == "director").limit(1)):
        raise AccountError("director_exists")
    return create_account(session, email, name, "director", password)


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def sign_in(session: Session, email: str, password: str) -> tuple[Account, str] | None:
    account = session.scalar(select(Account).where(Account.email == normal_email(email)))
    stored = account.password_hash if account else None
    try:
        _hasher.verify(stored or _dummy_hash, password)
    except Argon2Error:
        return None
    if account is None or stored is None or not account.active:
        return None
    return account, start_session(session, account)


def start_session(session: Session, account: Account) -> str:
    token = secrets.token_urlsafe(32)
    expires = (clock.now() + SESSION_LIFETIME).astimezone(UTC)
    session.add(
        LoginSession(token_hash=_digest(token), account_id=account.id, expires_at=expires)
    )
    return token


def account_for(session: Session, token: str) -> Account | None:
    found = session.get(LoginSession, _digest(token))
    if found is None:
        return None
    expires = found.expires_at
    if expires.tzinfo is None:  # SQLite drops the zone; the value is UTC.
        expires = expires.replace(tzinfo=UTC)
    account = session.get(Account, found.account_id)
    if expires <= clock.now() or account is None or not account.active:
        return None
    return account


def end_session(session: Session, token: str) -> None:
    session.execute(delete(LoginSession).where(LoginSession.token_hash == _digest(token)))


def set_active(session: Session, account: Account, active: bool) -> None:
    account.active = active
    if not active:
        session.execute(delete(LoginSession).where(LoginSession.account_id == account.id))
    announce(session, account, "account.changed")
