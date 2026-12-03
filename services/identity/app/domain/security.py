"""Passwords, tokens and the delay after wrong passwords (research R3)."""

import hashlib
import secrets
from datetime import datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

MIN_PASSWORD = 10
LINK_LIFETIME = timedelta(minutes=15)
SESSION_LIFETIME = {"parent": timedelta(days=30), "staff": timedelta(hours=12)}
FREE_ATTEMPTS = 5
ATTEMPT_WINDOW = timedelta(hours=1)
_hasher = PasswordHasher()
# Checked when there is no such account, so that the answer takes the same time.
DUMMY_HASH = _hasher.hash("no such account")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def password_matches(password_hash: str | None, password: str) -> bool:
    try:
        return _hasher.verify(password_hash or DUMMY_HASH, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def blocked_until(failures: list[datetime]) -> datetime | None:
    """After 5 wrong passwords, wait 30 s, doubling with each further one, at most 15 min."""
    if len(failures) < FREE_ATTEMPTS:
        return None
    seconds = min(30 * 2 ** (len(failures) - FREE_ATTEMPTS), 900)
    return max(failures) + timedelta(seconds=seconds)
