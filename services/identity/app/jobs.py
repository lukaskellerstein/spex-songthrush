"""Periodic jobs."""

from datetime import timedelta

from sqlalchemy import delete
from sqlalchemy.orm import Session

from songthrush_common import clock
from songthrush_common.outbox import OutboxMessage
from songthrush_common.scheduler import Job

from . import rules
from .models import LoginSession, RateEvent, SigninLink


def cleanup(session: Session) -> None:
    """Delete what can no longer be used."""
    now = clock.now()
    session.execute(delete(LoginSession).where(LoginSession.expires_at <= now))
    session.execute(delete(SigninLink).where(SigninLink.expires_at <= now))
    session.execute(delete(RateEvent).where(RateEvent.created_at <= now - rules.RATE_WINDOW))
    # Sent events that carry a link URL are not kept once the link has expired.
    session.execute(
        delete(OutboxMessage).where(
            OutboxMessage.type == "identity.signin_link_requested",
            OutboxMessage.published_at.is_not(None),
            OutboxMessage.occurred_at <= now - rules.LINK_TTL,
        )
    )


JOBS = [Job("cleanup", cleanup, every=timedelta(hours=1))]
