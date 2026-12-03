"""Email behind one interface (contracts/adapters.md). Only the file version is delivered."""

import re
from email.message import EmailMessage
from email.policy import SMTPUTF8
from pathlib import Path
from typing import Protocol

from common import clock


class EmailSender(Protocol):
    def send(self, key: str, to: str, subject: str, text: str, html: str | None = None) -> None:
        """Sending the same key again does nothing, on any day."""


def safe_key(key: str) -> str:
    return re.sub(r"[^A-Za-z0-9.-]", "-", key)


def write_once(directory: Path, key: str, suffix: str, content: bytes) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    name = safe_key(key)
    if any(directory.glob(f"*_{name}{suffix}")):
        return
    target = directory / f"{clock.today().isoformat()}_{name}{suffix}"
    temporary = directory / f".{name}.tmp"
    temporary.write_bytes(content)
    temporary.replace(target)


class FileEmailSender:
    def __init__(self, outbox: str) -> None:
        self.directory = Path(outbox) / "email"

    def send(self, key: str, to: str, subject: str, text: str, html: str | None = None) -> None:
        message = EmailMessage(policy=SMTPUTF8.clone(linesep="\n", max_line_length=998))
        message["From"] = "Songthrush <skola@songthrush.example>"
        message["To"] = to
        message["Subject"] = subject
        message.set_content(text, cte="8bit")
        if html:
            message.add_alternative(html, subtype="html", cte="8bit")
        write_once(self.directory, key, ".eml", message.as_bytes())
