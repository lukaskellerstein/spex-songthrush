"""In-process periodic and daily jobs, guarded by a Postgres advisory lock (AD-10)."""

import logging
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from . import clock
from .db import Database

log = logging.getLogger("songthrush.scheduler")

RETRY_AFTER = timedelta(minutes=5)


@dataclass(frozen=True)
class Job:
    """`fn(session)` must be idempotent. Give exactly one of `every` and `daily_at`.

    `daily_at` is Europe/Prague wall-clock time. A service started after that time
    runs the job once for the day.
    """

    name: str
    fn: Callable[[Session], None]
    every: timedelta | None = None
    daily_at: time | None = None

    def __post_init__(self) -> None:
        if (self.every is None) == (self.daily_at is None):
            raise ValueError(f"job {self.name}: give exactly one of every, daily_at")


def run_job(db: Database, job: Job) -> bool:
    """Run the job now unless it is already running elsewhere; True if it ran."""
    key = {"key": f"job:{job.name}"}
    with db.engine.connect() as lock:
        locked = lock.scalar(text("SELECT pg_try_advisory_lock(hashtextextended(:key, 0))"), key)
        lock.commit()
        if not locked:
            return False
        try:
            with db.session() as session:
                job.fn(session)
        finally:
            lock.execute(text("SELECT pg_advisory_unlock(hashtextextended(:key, 0))"), key)
            lock.commit()
    return True


class Scheduler:
    def __init__(self, db: Database, jobs: Sequence[Job]) -> None:
        self.db = db
        self.jobs = list(jobs)
        self._last_run: dict[str, datetime] = {}
        self._last_day: dict[str, date] = {}
        self._retry_at: dict[str, datetime] = {}
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def is_due(self, job: Job, now: datetime) -> bool:
        if job.name in self._retry_at and now < self._retry_at[job.name]:
            return False
        if job.every is not None:
            last = self._last_run.get(job.name)
            return last is None or now - last >= job.every
        local = now.astimezone(clock.PRAGUE)
        return local.time() >= job.daily_at and self._last_day.get(job.name) != local.date()

    def tick(self) -> list[str]:
        """Run every due job; returns the names of those that ran."""
        ran = []
        for job in self.jobs:
            now = clock.now()
            if not self.is_due(job, now):
                continue
            try:
                if run_job(self.db, job):
                    ran.append(job.name)
            except Exception:
                log.exception("job %s failed", job.name)
                self._retry_at[job.name] = now + RETRY_AFTER
                continue
            self._retry_at.pop(job.name, None)
            self._last_run[job.name] = now
            self._last_day[job.name] = now.astimezone(clock.PRAGUE).date()
        return ran

    def start(self) -> None:
        if not self.jobs:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="scheduler", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while not self._stop.is_set():
            self.tick()
            self._stop.wait(1)

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=15)
            self._thread = None
