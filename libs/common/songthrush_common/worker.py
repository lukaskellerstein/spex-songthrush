"""The background thread that talks to NATS: publishes the outbox and consumes.

It owns its connection and rebuilds it from scratch after any failure, so a service
starts, serves requests and stays healthy whether or not NATS is there.
"""

import asyncio
import logging
import threading
from collections.abc import Sequence

import nats

from .consumer import Subscription, handle_message, pull_subscription
from .db import Database
from .events import ensure_stream
from .outbox import publish_pending

log = logging.getLogger("songthrush.events")

POLL_SECONDS = 0.3
RECONNECT_SECONDS = 1.0


class EventWorker:
    def __init__(
        self,
        db: Database,
        nats_url: str,
        service_name: str,
        subscriptions: Sequence[Subscription] = (),
    ) -> None:
        self.db = db
        self.nats_url = nats_url
        self.service_name = service_name
        self.subscriptions = list(subscriptions)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._connected = False

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(
            target=lambda: asyncio.run(self._run()), name="events", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=15)
            self._thread = None

    async def _run(self) -> None:
        reported = False
        while not self._stop.is_set():
            try:
                await self._session()
            except Exception as error:
                if self._connected or not reported:
                    log.warning("NATS unavailable, will keep trying: %s", type(error).__name__)
                    reported = True
            if self._connected:
                reported = False
                self._connected = False
            await self._sleep(RECONNECT_SECONDS)

    async def _session(self) -> None:
        """One connection, until it fails or the worker is stopped."""

        async def quiet(error: Exception) -> None:
            log.debug("nats: %s", error)

        connection = await asyncio.wait_for(
            nats.connect(
                self.nats_url,
                allow_reconnect=False,
                max_reconnect_attempts=1,
                connect_timeout=2,
                ping_interval=10,
                error_cb=quiet,
            ),
            timeout=5,
        )
        tasks: list[asyncio.Task] = []
        try:
            js = connection.jetstream(timeout=5)
            await ensure_stream(js)
            self._connected = True
            log.info("connected to NATS")
            tasks.append(asyncio.create_task(self._publish(connection, js)))
            for subscription in self.subscriptions:
                tasks.append(asyncio.create_task(self._consume(connection, js, subscription)))
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            try:
                await asyncio.wait_for(connection.close(), timeout=2)
            except Exception:
                pass

    def _running(self, connection) -> bool:
        if self._stop.is_set():
            return False
        if not connection.is_connected:
            raise ConnectionError("NATS connection lost")
        return True

    async def _publish(self, connection, js) -> None:
        while self._running(connection):
            if await publish_pending(self.db, js) == 0:
                await self._sleep(POLL_SECONDS)

    async def _consume(self, connection, js, subscription: Subscription) -> None:
        pull = await pull_subscription(js, self.service_name, subscription)
        while self._running(connection):
            try:
                messages = await pull.fetch(1, timeout=1)
            except TimeoutError:  # nats.errors.TimeoutError subclasses it: nothing waiting
                continue
            for message in messages:
                await handle_message(self.db, subscription, message)

    async def _sleep(self, seconds: float) -> None:
        end = asyncio.get_running_loop().time() + seconds
        while not self._stop.is_set() and asyncio.get_running_loop().time() < end:
            await asyncio.sleep(0.1)
