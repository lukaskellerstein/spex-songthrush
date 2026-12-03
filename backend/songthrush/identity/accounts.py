"""Rules for accounts and sign-in. Callers commit."""

import hashlib
import hmac
import logging
import secrets
import uuid
from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from songthrush.common import auth, clock, events
from songthrush.common.fields import ACCOUNT_SAVED, MESSAGE_REQUESTED
from songthrush.identity.models import Account, LoginLink

log = logging.getLogger("songthrush.identity")

PASSWORD_MIN = 10
LINK_SECONDS = 15 * 60
# Who makes, resets and closes which staff accounts.
MANAGES = {"director": ("office", "teacher"), "office": ("teacher",)}


class AccountError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def normalise_email(email: str) -> str:
    return email.strip().lower()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}:{digest.hex()}"


_NO_ACCOUNT_HASH = hash_password(secrets.token_urlsafe())


def password_matches(password: str, stored: str) -> bool:
    salt, digest = stored.split(":")
    candidate = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    return hmac.compare_digest(candidate.hex(), digest)


def find_by_email(db: Session, email: str) -> Account | None:
    return db.scalar(select(Account).where(Account.email == normalise_email(email)))


def _create(
    db: Session,
    email: str,
    name: str,
    role: str,
    password: str | None,
    account_id: str | None = None,
) -> Account:
    if find_by_email(db, email):
        raise AccountError("email_taken")
    account = Account(
        id=account_id or str(uuid.uuid4()),
        email=normalise_email(email),
        name=name.strip(),
        role=role,
        password_hash=None if password is None else hash_password(password),
        active=True,
    )
    db.add(account)
    db.flush()
    return account


def _check_password(password: str) -> None:
    if len(password) < PASSWORD_MIN:
        raise AccountError("password_too_short")


def _tell(db: Session, account: Account) -> None:
    """Let the other services know about a staff account."""
    data = {key: getattr(account, key) for key in ("id", "email", "name", "role", "active")}
    events.publish(db, ACCOUNT_SAVED, data)


def create_staff(db: Session, email: str, name: str, role: str, password: str) -> Account:
    _check_password(password)
    account = _create(db, email, name, role, password)
    _tell(db, account)
    return account


def create_parent(db: Session, email: str, name: str) -> Account:
    return _create(db, email, name, "parent", None)


def end_sessions(db: Session, account: Account) -> None:
    """Sign the account out everywhere."""
    before = clock.now()
    auth.revoke(db, account.id, before)
    events.publish(db, auth.SESSIONS_REVOKED, {"account_id": account.id, "before": before})


def set_password(db: Session, account: Account, password: str) -> None:
    _check_password(password)
    account.password_hash = hash_password(password)
    end_sessions(db, account)


def close(db: Session, account: Account) -> None:
    account.active = False
    end_sessions(db, account)
    if account.role != "parent":
        _tell(db, account)


def on_account_requested(db: Session, event_id: str, data: dict[str, Any]) -> None:
    """School keeps a family or a teacher: make its account (no password), or change it."""
    role, email, name = data["role"], normalise_email(data["email"]), data["name"].strip()
    account = db.get(Account, data["account_id"])
    other = find_by_email(db, email)
    if role not in ("parent", "teacher") or (other and other is not account):
        log.warning("no %s account for event %s: refused or email taken", role, event_id)
    elif account is None:
        _create(db, email, name, role, None, account_id=data["account_id"])
    elif account.role == role:
        if account.email != email:
            # Whoever reads the old mailbox must not stay signed in.
            db.execute(delete(LoginLink).where(LoginLink.account_id == account.id))
            end_sessions(db, account)
        account.email, account.name = email, name


def on_family_access(db: Session, event_id: str, data: dict[str, Any]) -> None:
    """A family that left stops signing in; undone, it signs in again."""
    account = db.get(Account, data["account_id"])
    if account is None:
        # The request for the account is still on its way: the bus tries again.
        raise LookupError(f"no account {data['account_id']}")
    if account.role != "parent":
        return
    account.active = not data["stopped"]
    if data["stopped"]:
        end_sessions(db, account)


def on_family_deleted(db: Session, event_id: str, data: dict[str, Any]) -> None:
    account = db.get(Account, data["account_id"])
    if account is None or account.role != "parent":
        return
    end_sessions(db, account)
    db.execute(delete(LoginLink).where(LoginLink.account_id == account.id))
    db.delete(account)


def set_up_director(db: Session, email: str, name: str | None, password: str) -> str:
    """Make the first director, or reset the password of the one that exists."""
    director = db.scalar(select(Account).where(Account.role == "director"))
    if director is None:
        create_staff(db, email, name or "Ředitel", "director", password)
        return "created"
    if director.email != normalise_email(email):
        raise AccountError(f"the director account is {director.email}")
    set_password(db, director, password)
    if name:
        director.name = name.strip()
        _tell(db, director)
    return "reset"


def check_login(db: Session, email: str, password: str) -> Account | None:
    account = find_by_email(db, email)
    usable = account is not None and account.active and account.password_hash is not None
    stored = account.password_hash if usable and account else None
    # Hash also when there is no account, so the time does not tell which emails exist.
    matches = password_matches(password, stored or _NO_ACCOUNT_HASH)
    return account if stored and matches else None


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def request_link(db: Session, email: str, language: str) -> None:
    """Send a sign-in link, if the email belongs to a parent."""
    account = find_by_email(db, email)
    if account is None or account.role != "parent" or not account.active:
        return
    token = secrets.token_urlsafe(32)
    db.add(
        LoginLink(
            token_hash=_token_hash(token),
            account_id=account.id,
            expires_at=clock.now() + LINK_SECONDS,
        )
    )
    # Messages uses the family's language; `language`, that of the sign-in page, is for an
    # account that has no family.
    message = {"kind": "signin_link", "account_id": account.id, "data": {"token": token}}
    to = {"to": account.email, "name": account.name, "language": language}
    events.publish(db, MESSAGE_REQUESTED, {**message, **to})


def redeem_link(db: Session, token: str) -> Account | None:
    now = clock.now()
    # One statement, so two requests cannot both use the link.
    account_id = db.scalar(
        update(LoginLink)
        .where(
            LoginLink.token_hash == _token_hash(token),
            LoginLink.used_at.is_(None),
            LoginLink.expires_at > now,
        )
        .values(used_at=now)
        .returning(LoginLink.account_id)
    )
    if account_id is None:
        return None
    account = db.get(Account, account_id)
    return account if account and account.active else None
