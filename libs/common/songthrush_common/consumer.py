"""Durable consumers: one per service and event; failures retried, never dropped."""

import asyncio
import logging
import traceback
from collections.abc import Callable
from dataclasses import dataclass

from nats.js.api import AckPolicy, ConsumerConfig, DeliverPolicy
from sqlalchemy.orm import Session

from . import inbox
from .db import Database
from .events import STREAM, Envelope, subject_for

log = logging.getLogger("songthrush.consumer")

MAX_DELAY_SECONDS = 60
ACK_WAIT_SECONDS = 30

Handler = Callable[[Session, Envelope], None]


@dataclass(frozen=True)
class Subscription:
    event_type: str
    handler: Handler


def durable_name(service_name: str, event_type: str) -> str:
    return f"{service_name}--{event_type.replace('.', '_')}"


def retry_delay(deliveries: int) -> int:
    """1, 2, 4, ... seconds, at most 60."""
    return min(MAX_DELAY_SECONDS, 2 ** min(max(deliveries - 1, 0), 6))


def process(db: Database, subscription: Subscription, envelope: Envelope) -> bool:
    """Handle once: the inbox row and the handler's effects commit together."""
    with db.session() as session:
        if not inbox.claim(session, envelope.id, envelope.type):
            return False
        subscription.handler(session, envelope)
    return True


async def handle_message(db: Database, subscription: Subscription, message) -> None:
    try:
        envelope = Envelope.from_bytes(message.data)
        await asyncio.to_thread(process, db, subscription, envelope)
    except Exception as error:
        deliveries = message.metadata.num_delivered
        delay = retry_delay(deliveries)
        # The exception text is left out: it may quote the payload (sign-in links).
        log.error(
            "handling %s failed (delivery %s, retry in %ss): %s\n%s",
            subscription.event_type,
            deliveries,
            delay,
            type(error).__name__,
            "".join(traceback.format_tb(error.__traceback__)),
        )
        await message.nak(delay=delay)
        return
    await message.ack()


async def pull_subscription(js, service_name: str, subscription: Subscription):
    return await js.pull_subscribe(
        subject_for(subscription.event_type),
        durable=durable_name(service_name, subscription.event_type),
        stream=STREAM,
        config=ConsumerConfig(
            ack_policy=AckPolicy.EXPLICIT,
            deliver_policy=DeliverPolicy.ALL,
            ack_wait=ACK_WAIT_SECONDS,
            max_deliver=-1,
        ),
    )
