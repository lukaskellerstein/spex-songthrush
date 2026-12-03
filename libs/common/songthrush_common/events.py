"""The event stream and envelope (AD-5)."""

import asyncio
import json
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

import nats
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


async def delete_messages(js: JetStreamContext, goes: Callable[[Envelope], bool]) -> int:
    """Take out of the stream, for good (the server overwrites them), every message that
    `goes` picks; returns how many."""
    try:
        state = (await js.stream_info(STREAM)).state
    except NotFoundError:
        return 0
    deleted = 0
    for seq in range(max(state.first_seq, 1), state.last_seq + 1):
        try:
            message = await js.get_msg(STREAM, seq)
        except NotFoundError:  # deleted before
            continue
        try:
            envelope = Envelope.from_bytes(message.data)
        except (ValueError, KeyError, TypeError):
            continue
        if goes(envelope):
            await js.delete_msg(STREAM, seq)
            deleted += 1
    return deleted


def delete_stream(nats_url: str) -> bool:
    """Remove the stream with everything in it and its consumers; False if there is none.

    For a restore, with the services stopped: they make both again when they start.
    """

    async def run() -> bool:
        connection = await nats.connect(
            nats_url, allow_reconnect=False, max_reconnect_attempts=1, connect_timeout=2
        )
        try:
            return await connection.jetstream(timeout=10).delete_stream(STREAM)
        except NotFoundError:
            return False
        finally:
            await connection.close()

    return asyncio.run(run())


def clear_stream(nats_url: str, goes: Callable[[Envelope], bool]) -> int:
    """`delete_messages` over a connection of its own, for a job (no event loop there)."""

    async def run() -> int:
        connection = await nats.connect(
            nats_url, allow_reconnect=False, max_reconnect_attempts=1, connect_timeout=2
        )
        try:
            return await delete_messages(connection.jetstream(timeout=5), goes)
        finally:
            await connection.close()

    return asyncio.run(run())
