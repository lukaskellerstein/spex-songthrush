"""Email and text messages, each behind one interface. The only implementations write
files into the outbox folder; a real mail or SMS service implements the same methods."""
from datetime import UTC, datetime
from email import policy
from email.message import EmailMessage
from pathlib import Path
from typing import Protocol

from st_common.config import env


class EmailSender(Protocol):
    def send(self, key: str, to: str, subject: str, body: str) -> None: ...

    def forget(self, key: str) -> None: ...


class SmsSender(Protocol):
    def send(self, key: str, to: str, text: str) -> None: ...

    def forget(self, key: str) -> None: ...


class _Folder:
    kind = suffix = ""

    def folder(self) -> Path:
        path = Path(env("OUTBOX_DIR", "/outbox")) / self.kind
        path.mkdir(parents=True, exist_ok=True)
        return path

    def write(self, key: str, content: str) -> None:
        # The same key is the same message: writing it again does not send it twice.
        if not any(self.folder().glob(f"*_{key}{self.suffix}")):
            stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
            target = self.folder() / f"{stamp}_{key}{self.suffix}"
            part = target.with_suffix(".part")
            part.write_text(content, encoding="utf-8")
            part.rename(target)

    def forget(self, key: str) -> None:
        for path in self.folder().glob(f"*_{key}{self.suffix}"):
            path.unlink()


class FileEmailSender(_Folder):
    kind, suffix = "email", ".eml"

    def send(self, key: str, to: str, subject: str, body: str) -> None:
        message = EmailMessage()
        message["From"] = env("MAIL_FROM", "Songthrush <skola@songthrush.example>")
        # A header is one line, whatever a name that somebody typed contains.
        message["To"] = "".join(to.split())
        message["Subject"] = " ".join(subject.split())
        message.set_content(body, cte="8bit")
        self.write(key, message.as_bytes(policy=policy.default.clone(utf8=True)).decode("utf-8", "replace"))


class FileSmsSender(_Folder):
    kind, suffix = "sms", ".txt"

    def send(self, key: str, to: str, text: str) -> None:
        self.write(key, f"To: {to}\n\n{text}\n")


email_sender: EmailSender = FileEmailSender()
sms_sender: SmsSender = FileSmsSender()
