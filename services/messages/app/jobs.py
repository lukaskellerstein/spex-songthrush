"""Periodic and daily jobs (AD-10)."""

from datetime import timedelta

from songthrush_common.scheduler import Job

from . import delivery
from .email import EmailSender
from .sms import SmsSender


def jobs(email_sender: EmailSender, sms_sender: SmsSender) -> list[Job]:
    """The jobs, bound to the senders they deliver through."""
    return [
        Job(
            "send",
            lambda session: delivery.send_due(session, email_sender, sms_sender),
            every=timedelta(seconds=1),
        )
    ]
