"""The event stream and envelope (AD-5)."""

import json
import uuid
from dataclasses import dataclass
from datetime import datetime

from nats.js import JetStreamContext
from nats.js.api import StorageType, StreamConfig
from nats.js.errors import NotFoundError

STREAM = "SONGTHRUSH"
SUBJECT_PREFIX = "songthrush."


@dataclass(frozen=True)
class Envelope:
    id: uuid.UUID
    type: str  # "<service>.<name>"
    occurred_at: datetime
    data: dict

    def to_bytes(self) -> bytes:
        return json.dumps(
            {
                "id": str(self.id),
                "type": self.type,
                "occurred_at": self.occurred_at.isoformat(),
                "data": self.data,
            },
            ensure_ascii=False,
        ).encode()

    @classmethod
    def from_bytes(cls, raw: bytes) -> "Envelope":
        body = json.loads(raw)
        return cls(
            id=uuid.UUID(body["id"]),
            type=body["type"],
            occurred_at=datetime.fromisoformat(body["occurred_at"]),
            data=body["data"],
        )


def subject_for(event_type: str) -> str:
    return SUBJECT_PREFIX + event_type


async def ensure_stream(js: JetStreamContext) -> None:
    """Create the stream if missing. It has no limits, so nothing is ever dropped."""
    try:
        await js.stream_info(STREAM)
    except NotFoundError:
        await js.add_stream(
            StreamConfig(name=STREAM, subjects=[SUBJECT_PREFIX + ">"], storage=StorageType.FILE)
        )
