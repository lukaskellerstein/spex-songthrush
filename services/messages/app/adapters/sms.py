"""Text messages behind one interface (contracts/adapters.md). Only the file version exists."""

from pathlib import Path
from typing import Protocol

from app.adapters.email import write_once


class SmsSender(Protocol):
    def send(self, key: str, to: str, text: str) -> None:
        """Sending the same key again does nothing, on any day."""


class FileSmsSender:
    def __init__(self, outbox: str) -> None:
        self.directory = Path(outbox) / "sms"

    def send(self, key: str, to: str, text: str) -> None:
        write_once(self.directory, key, ".txt", f"To: {to}\n\n{text}\n".encode())
