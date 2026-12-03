"""Periodic and daily jobs (AD-10)."""

from datetime import timedelta

from sqlalchemy import delete
from sqlalchemy.orm import Session

from songthrush_common import clock
from songthrush_common.scheduler import Job

from . import rules
from .models import ApplyAttempt


def forget_apply_attempts(session: Session) -> None:
    """Addresses are kept only as long as the rate limit counts them."""
    since = clock.now() - rules.APPLY_WINDOW
    session.execute(delete(ApplyAttempt).where(ApplyAttempt.created_at <= since))


JOBS: list[Job] = [
    Job("forget-apply-attempts", forget_apply_attempts, every=timedelta(hours=1)),
]
