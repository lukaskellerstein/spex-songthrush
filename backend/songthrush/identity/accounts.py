"""Rules for accounts and sign-in. Callers commit."""

import hashlib
import hmac
import secrets
import uuid

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from songthrush.common import auth, clock, events
from songthrush.identity.models import Account, LoginLink

PASSWORD_MIN = 10
LINK_SECONDS = 15 * 60
EMAIL_REQUESTED = "songthrush.email.requested"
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


def _create(db: Session, email: str, name: str, role: str, password: str | None) -> Account:
    if find_by_email(db, email):
        raise AccountError("email_taken")
    account = Account(
        id=str(uuid.uuid4()),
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


def create_staff(db: Session, email: str, name: str, role: str, password: str) -> Account:
    _check_password(password)
    return _create(db, email, name, role, password)


def create_parent(db: Session, email: str, name: str) -> Account:
    """The first application (006) makes parent accounts with this."""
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


def request_link(db: Session, email: str, language: str, public_url: str) -> None:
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
    # The token is after "#", so web servers never see or log it.
    link = f"{public_url}/signin?lang={language}#token={token}"
    if language == "en":
        subject = "Your Songthrush sign-in link"
        body = (
            f"Hello {account.name},\n\nsign in with this link:\n{link}\n\n"
            "It works once, for 15 minutes.\n"
        )
    else:
        subject = "Váš přihlašovací odkaz do Songthrush"
        body = (
            f"Dobrý den, {account.name},\n\npřihlaste se tímto odkazem:\n{link}\n\n"
            "Odkaz lze použít jednou a platí 15 minut.\n"
        )
    events.publish(db, EMAIL_REQUESTED, {"to": account.email, "subject": subject, "body": body})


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
