"""Operations on accounts shared by the API, the event handler and the command line."""

import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from songthrush_common import clock, outbox

from . import rules, security
from .models import Account, LoginSession, SigninLink


def announce(session: Session, account: Account) -> None:
    """Publish the account's whole current state as `identity.account_changed`."""
    account.version = (account.version or 0) + 1
    session.flush()  # gives a new account its id
    outbox.publish(
        session,
        "identity.account_changed",
        {
            "account_id": account.id,
            "email": account.email,
            "name": account.name,
            "role": account.role,
            "family_id": account.family_id,
            "active": account.active,
            "version": account.version,
        },
    )


def end_sessions(session: Session, account_id: uuid.UUID) -> None:
    session.execute(delete(LoginSession).where(LoginSession.account_id == account_id))


def end_unused_links(session: Session, account_id: uuid.UUID) -> None:
    session.execute(
        delete(SigninLink).where(SigninLink.account_id == account_id, SigninLink.used_at.is_(None))
    )


def staff_by_email(session: Session, email: str, lock: bool = False) -> Account | None:
    query = select(Account).where(Account.email == email, Account.role != "parent")
    return session.scalar(query.with_for_update(read=True) if lock else query)


def set_password(session: Session, account: Account, password: str) -> None:
    account.password_hash = security.hash_password(password)
    end_sessions(session, account.id)


def start_session(session: Session, account: Account) -> str:
    """Create a session and return its token (only the hash is kept)."""
    token = security.new_token()
    session.add(
        LoginSession(
            token_hash=security.token_hash(token),
            account_id=account.id,
            expires_at=clock.now() + rules.session_ttl(account.role),
        )
    )
    return token


def account_of_session(session: Session, token: str) -> Account | None:
    return session.scalar(
        select(Account)
        .join(LoginSession, LoginSession.account_id == Account.id)
        .where(
            LoginSession.token_hash == security.token_hash(token),
            LoginSession.expires_at > clock.now(),
            Account.active,
        )
    )


def end_session(session: Session, token: str) -> None:
    session.execute(
        delete(LoginSession).where(LoginSession.token_hash == security.token_hash(token))
    )
