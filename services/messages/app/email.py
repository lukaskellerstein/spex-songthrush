"""The one interface for email (AD-9, PRD D3) and its file implementation."""

import os
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from email.headerregistry import Address
from email.message import EmailMessage
from email.policy import EmailPolicy
from email.utils import format_datetime
from pathlib import Path
from typing import Protocol

from .config import Settings

# Raw UTF-8 headers and body: the file is readable and a link is never broken.
_POLICY = EmailPolicy(utf8=True, cte_type="8bit", max_line_length=0, linesep="\n")


@dataclass(frozen=True)
class Email:
    id: uuid.UUID  # the same message sent again has the same id
    created_at: datetime
    to_address: str
    to_name: str
    subject: str
    body: str


class EmailSender(Protocol):
    def send(self, email: Email) -> None:
        """Deliver, or raise. Sending the same `id` again must not add a second message."""

    def erase(self, message_id: uuid.UUID) -> None:
        """Remove whatever is kept of a message, or raise; also if nothing is."""


class FileEmailSender:
    """One `.eml` file per message in `<outbox>/email/`."""

    def __init__(self, outbox_dir: str, sender: str) -> None:
        self.directory = Path(outbox_dir) / "email"
        self.sender = sender

    def send(self, email: Email) -> None:
        message = EmailMessage(policy=_POLICY)
        message["From"] = self.sender
        message["To"] = Address(" ".join(email.to_name.split()), addr_spec=email.to_address)
        message["Subject"] = " ".join(email.subject.split())
        message["Date"] = format_datetime(email.created_at.astimezone(UTC))
        message["Message-ID"] = f"<{email.id}@songthrush>"
        message.set_content(email.body, charset="utf-8", cte="8bit")

        self.directory.mkdir(parents=True, exist_ok=True)
        stamp = email.created_at.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
        target = self.directory / f"{stamp}-{email.id}.eml"
        temporary = self.directory / f".{target.name}.tmp"
        with open(temporary, "wb") as file:
            file.write(message.as_bytes())
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, target)  # appears complete or not at all

    def erase(self, message_id: uuid.UUID) -> None:
        # The file and one left half written (`.<name>.tmp`).
        for path in self.directory.glob(f"*-{message_id}.eml*"):
            path.unlink(missing_ok=True)


def make_sender(settings: Settings) -> EmailSender:
    if settings.email_sender == "file":
        return FileEmailSender(settings.outbox_dir, settings.email_from)
    raise ValueError(f"unknown EMAIL_SENDER {settings.email_sender!r}")
