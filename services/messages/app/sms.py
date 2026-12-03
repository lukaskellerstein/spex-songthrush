"""The one interface for SMS (AD-9, PRD D3) and its file implementation."""

import os
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from .config import Settings


@dataclass(frozen=True)
class Sms:
    id: uuid.UUID  # the same message sent again has the same id
    created_at: datetime
    to_number: str
    body: str


class SmsSender(Protocol):
    def send(self, sms: Sms) -> None:
        """Deliver, or raise. Sending the same `id` again must not add a second message."""

    def erase(self, message_id: uuid.UUID) -> None:
        """Remove whatever is kept of a message, or raise; also if nothing is."""


class FileSmsSender:
    """One `.txt` file per message in `<outbox>/sms/`: `To: <number>`, a blank line, the text."""

    def __init__(self, outbox_dir: str) -> None:
        self.directory = Path(outbox_dir) / "sms"

    def send(self, sms: Sms) -> None:
        content = f"To: {' '.join(sms.to_number.split())}\n\n{sms.body}\n"
        self.directory.mkdir(parents=True, exist_ok=True)
        stamp = sms.created_at.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
        target = self.directory / f"{stamp}-{sms.id}.txt"
        temporary = self.directory / f".{target.name}.tmp"
        with open(temporary, "wb") as file:
            file.write(content.encode("utf-8"))
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, target)  # appears complete or not at all

    def erase(self, message_id: uuid.UUID) -> None:
        # The file and one left half written (`.<name>.tmp`).
        for path in self.directory.glob(f"*-{message_id}.txt*"):
            path.unlink(missing_ok=True)


def make_sms_sender(settings: Settings) -> SmsSender:
    if settings.sms_sender == "file":
        return FileSmsSender(settings.outbox_dir)
    raise ValueError(f"unknown SMS_SENDER {settings.sms_sender!r}")
