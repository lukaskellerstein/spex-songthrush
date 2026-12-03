"""Periodic and daily jobs (AD-10)."""

from datetime import time, timedelta

from sqlalchemy import delete
from sqlalchemy.orm import Session

from songthrush_common import clock
from songthrush_common.scheduler import Job

from . import lessons, makeups, privacy, reenrolment, rules
from .config import Settings
from .models import ApplyAttempt


def forget_apply_attempts(session: Session) -> None:
    """Addresses are kept only as long as the rate limit counts them."""
    since = clock.now() - rules.APPLY_WINDOW
    session.execute(delete(ApplyAttempt).where(ApplyAttempt.created_at <= since))


JOBS: list[Job] = [
    Job("forget-apply-attempts", forget_apply_attempts, every=timedelta(hours=1)),
    # Also runs at start: enrolments older than lessons get theirs then.
    Job("sync-lessons", lessons.sync_all, every=timedelta(hours=1)),
    Job("expire-reenrolments", reenrolment.expire, daily_at=time(0, 5)),
    Job("refunds-due", makeups.refunds_due, daily_at=time(2, 0)),
    Job("erase-families", privacy.erase_families, daily_at=time(3, 0)),
]


def jobs(settings: Settings) -> list[Job]:
    """With the jobs that need to know where things are."""
    clear = Job(
        "clear-stream",
        lambda session: privacy.clear_stream(session, settings.nats_url),
        daily_at=time(3, 30),
    )
    return [*JOBS, clear]
