"""A family's data in identity: what the export holds and what erasure removes."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from songthrush_common import erasure, outbox
from songthrush_common.auth import require_service
from songthrush_common.db import SessionDep

from .models import Account, LoginSession, RateEvent, SigninLink

# Every table is one or the other; a test fails when a new one is in neither.
FAMILY_TABLES = frozenset({"accounts", "sessions", "signin_links", "rate_events", "outbox"})
OTHER_TABLES = frozenset({"inbox", "erased_families", "alembic_version"})


def _accounts(session: Session, family_id: uuid.UUID, lock: bool = False) -> list[Account]:
    query = select(Account).where(Account.family_id == family_id, Account.role == "parent")
    return list(session.scalars(query.with_for_update() if lock else query))


def _rate_events(session: Session, account: Account) -> list[RateEvent]:
    """The counted attempts for the account's address, unless another account uses it."""
    shared = session.scalar(
        select(Account.id).where(Account.email == account.email, Account.id != account.id).limit(1)
    )
    if shared:
        return []
    keys = [f"link:email:{account.email}", f"password:email:{account.email}"]
    return list(
        session.scalars(
            select(RateEvent).where(RateEvent.key.in_(keys)).order_by(RateEvent.created_at)
        )
    )


def export(session: Session, family_id: uuid.UUID) -> dict:
    """Never a password or token hash, and no link URL."""
    accounts = _accounts(session, family_id)
    ids = [account.id for account in accounts]
    sessions = session.scalars(
        select(LoginSession)
        .where(LoginSession.account_id.in_(ids))
        .order_by(LoginSession.created_at)
    )
    links = session.scalars(
        select(SigninLink).where(SigninLink.account_id.in_(ids)).order_by(SigninLink.created_at)
    )
    return {
        "accounts": erasure.records(accounts, without=("password_hash",)),
        "sessions": erasure.records(sessions, without=("token_hash",)),
        "signin_links": erasure.records(links, without=("token_hash",)),
        "rate_events": erasure.records(
            event for account in accounts for event in _rate_events(session, account)
        ),
        "events": outbox.family_events(session, family_id, without=("url",)),
    }


def erase(session: Session, family_id: uuid.UUID) -> None:
    erasure.mark_erased(session, family_id)
    # The account first: it waits for a link request or sign-in under way, whose rows
    # the statements below then see. Sessions and links go with it.
    for account in _accounts(session, family_id, lock=True):
        for event in _rate_events(session, account):
            session.delete(event)
        session.execute(delete(Account).where(Account.id == account.id))
    session.flush()
    outbox.forget_family(session, family_id)


router = APIRouter()


@router.get("/internal/families/{family_id}/export", dependencies=[Depends(require_service)])
def export_family(family_id: uuid.UUID, session: SessionDep):
    return export(session, family_id)
