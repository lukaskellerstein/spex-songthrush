"""Identity's rules as pure functions (PRD D6, A18)."""

import re
from datetime import timedelta
from urllib.parse import quote

LANGUAGES = ("cs", "en")
PARENT_SESSION = timedelta(days=30)
STAFF_SESSION = timedelta(hours=12)
LINK_TTL = timedelta(minutes=30)
MIN_PASSWORD_LENGTH = 10

RATE_WINDOW = timedelta(minutes=15)
PASSWORD_FAILURES_PER_EMAIL = 5
PASSWORD_FAILURES_PER_ADDRESS = 30
LINK_REQUESTS_PER_EMAIL = 3
LINK_REQUESTS_PER_ADDRESS = 20

# Which accounts each role may create, deactivate, activate and give a new password.
# Nobody manages directors (the setup command does) or parents (family events do).
_MANAGES = {"director": ("office", "teacher"), "office": ("teacher",)}

_EMAIL = re.compile(r"^[^@\s,;<>\"()]+@[^@\s,;<>\"()]+\.[^@\s,;<>\"()]+$")


def manageable_roles(caller_role: str) -> tuple[str, ...]:
    return _MANAGES.get(caller_role, ())


def may_manage(caller_role: str, target_role: str) -> bool:
    return target_role in manageable_roles(caller_role)


def normalise_email(email: str) -> str:
    return email.strip().lower()


def is_email(email: str) -> bool:
    return len(email) <= 254 and email.isprintable() and _EMAIL.match(email) is not None


def password_long_enough(password: str) -> bool:
    return len(password) >= MIN_PASSWORD_LENGTH


def session_ttl(role: str) -> timedelta:
    return PARENT_SESSION if role == "parent" else STAFF_SESSION


def signin_link_url(public_url: str, token: str) -> str:
    # In the fragment: browsers never send it to a server, so no access log has it.
    return f"{public_url.rstrip('/')}/signin/link#token={quote(token)}"


def is_newer(version: int, applied: int | None) -> bool:
    return applied is None or version > applied
