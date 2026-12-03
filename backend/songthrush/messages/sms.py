"""The one interface for text messages. The only implementation writes files; nothing is sent."""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class TextMessage:
    to: str  # the phone number
    text: str


class TextSender(Protocol):
    def send(self, message: TextMessage, message_id: str) -> None:
        """Sending the same message_id again must not send a second text message."""


class OutboxTextSender:
    def __init__(self, outbox_dir: str) -> None:
        self.folder = Path(outbox_dir) / "sms"

    def send(self, message: TextMessage, message_id: str) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        partial = self.folder / f".{message_id}.partial"
        partial.write_text(f"To: {message.to}\n\n{message.text}\n", encoding="utf-8")
        os.replace(partial, self.folder / f"{message_id}.txt")
