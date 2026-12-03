"""The one interface for email. The only implementation writes files; nothing is sent."""

import os
from dataclasses import dataclass
from email.message import EmailMessage
from email.policy import default
from pathlib import Path
from typing import Protocol

SENDER = "Songthrush <skola@songthrush.local>"


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    body: str


class EmailSender(Protocol):
    def send(self, email: Email, message_id: str) -> None:
        """Sending the same message_id again must not send a second email."""


class OutboxEmailSender:
    def __init__(self, outbox_dir: str) -> None:
        self.folder = Path(outbox_dir) / "email"

    def send(self, email: Email, message_id: str) -> None:
        message = EmailMessage(policy=default.clone(utf8=True))
        message["From"] = SENDER
        message["To"] = email.to
        message["Subject"] = email.subject
        message.set_content(email.body, cte="8bit")
        self.folder.mkdir(parents=True, exist_ok=True)
        partial = self.folder / f".{message_id}.partial"
        partial.write_bytes(bytes(message))
        os.replace(partial, self.folder / f"{message_id}.eml")
