"""Periodic and daily jobs (AD-10)."""

from datetime import time

from songthrush_common.scheduler import Job

from . import payments, privacy
from .config import Settings


def jobs(settings: Settings) -> list[Job]:
    """With the jobs that need to know how the school is set up."""
    cards = settings.cards_offered
    keep = settings.bank_words_keep_days
    return [
        # Reminders after 7 days, blocks after 30 (A8).
        Job("unpaid", lambda session: payments.unpaid_job(session, cards), daily_at=time(6, 0)),
        Job("purge-invoices", privacy.purge_invoices, daily_at=time(4, 0)),
        Job(
            "forget-bank-words",
            lambda session: payments.forget_bank_words(session, keep),
            daily_at=time(4, 30),
        ),
    ]
