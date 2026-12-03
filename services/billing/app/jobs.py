"""Periodic and daily jobs (AD-10)."""

from datetime import time

from songthrush_common.scheduler import Job

from . import payments, privacy

JOBS: list[Job] = [
    # Reminders after 7 days, blocks after 30 (A8).
    Job("unpaid", payments.unpaid_job, daily_at=time(6, 0)),
    Job("purge-invoices", privacy.purge_invoices, daily_at=time(4, 0)),
]
