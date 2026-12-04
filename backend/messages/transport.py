"""How a message leaves the system. Only files for now; a real provider replaces these."""

import os
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.policy import SMTPUTF8
from pathlib import Path
from typing import Protocol

SENDER = "Songthrush <skola@songthrush.example>"


@dataclass(frozen=True)
class Attachment:
    name: str
    content: bytes
    mime: str = "application/pdf"


@dataclass(frozen=True)
class Email:
    id: str
    to: str
    subject: str
    body: str
    attachments: list[Attachment] = field(default_factory=list)


class EmailSender(Protocol):
    def send(self, email: Email) -> None: ...
    def delete(self, message_id: str) -> None:
        """Remove any copy kept of a sent message."""
        ...


class TextSender(Protocol):
    def send(self, message_id: str, phone: str, text: str) -> None: ...
    def delete(self, message_id: str) -> None: ...


def _write(folder: Path, name: str, content: bytes) -> None:
    """The name comes from the message id, so sending again only rewrites the same file."""
    folder.mkdir(parents=True, exist_ok=True)
    temporary = folder / f".{name}.tmp"
    temporary.write_bytes(content)
    os.replace(temporary, folder / name)


class FileEmailSender:
    def __init__(self, outbox: str) -> None:
        self.folder = Path(outbox) / "email"

    def send(self, email: Email) -> None:
        message = EmailMessage(policy=SMTPUTF8)
        message["From"] = SENDER
        message["To"] = email.to
        message["Subject"] = email.subject
        message.set_content(email.body, cte="8bit")
        for attachment in email.attachments:
            maintype, subtype = attachment.mime.split("/")
            message.add_attachment(
                attachment.content, maintype=maintype, subtype=subtype, filename=attachment.name
            )
        _write(self.folder, f"{email.id}.eml", message.as_bytes())

    def delete(self, message_id: str) -> None:
        (self.folder / f"{message_id}.eml").unlink(missing_ok=True)


class FileTextSender:
    def __init__(self, outbox: str) -> None:
        self.folder = Path(outbox) / "sms"

    def send(self, message_id: str, phone: str, text: str) -> None:
        _write(self.folder, f"{message_id}.txt", f"To: {phone}\n\n{text}\n".encode())

    def delete(self, message_id: str) -> None:
        (self.folder / f"{message_id}.txt").unlink(missing_ok=True)
