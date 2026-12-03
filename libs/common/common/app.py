"""Builds a service: health, pause for backups, events and catch-up jobs."""

import asyncio
import logging
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI

from common import web
from common.auth import load_public_key, require
from common.config import Settings
from common.db import Database
from common.events import Bus

log = logging.getLogger("songthrush.app")


@dataclass(frozen=True)
class Job:
    """A job must be idempotent: it runs at start and again every interval."""

    name: str
    run: Callable[[], object]
    every_seconds: float = 60


async def _run_job(app: FastAPI, job: Job) -> None:
    while True:
        if not app.state.paused:
            try:
                await asyncio.to_thread(job.run)
            except asyncio.CancelledError:
                raise
            except Exception as error:
                log.error("job %s failed: %s", job.name, type(error).__name__)
        await asyncio.sleep(job.every_seconds)


def create_app(
    settings: Settings,
    db: Database,
    bus: Bus,
    routers: list[APIRouter],
    jobs: list[Job] | None = None,
    csrf_exempt: tuple[str, ...] = (),
    public_key: object | None = None,
    start_bus: bool = True,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        web.configure_logging()
        if app.state.public_key is None:
            app.state.public_key = load_public_key(Path(settings.keys_dir))
        tasks = []
        if start_bus:
            await bus.start()
            all_jobs = [Job("purge-outbox", bus.purge, 3600), *(jobs or [])]
            tasks = [asyncio.create_task(_run_job(app, job)) for job in all_jobs]
        yield
        for task in tasks:
            task.cancel()
        if start_bus:
            await bus.stop()

    app = FastAPI(title=f"Songthrush {settings.service}", lifespan=lifespan)
    app.state.settings, app.state.db, app.state.bus = settings, db, bus
    app.state.paused = False
    app.state.public_key = public_key
    web.install(app, csrf_exempt=csrf_exempt)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"service": settings.service, "status": "ok"}

    @app.post("/internal/pause")
    def pause() -> dict[str, bool]:
        app.state.paused = True
        return {"paused": True}

    @app.post("/internal/resume")
    def resume() -> dict[str, bool]:
        app.state.paused = False
        return {"paused": False}

    @app.get("/internal/pending")
    async def pending() -> dict[str, int]:
        return {"pending": await bus.pending() if start_bus else 0}

    @app.get("/lagging", dependencies=[Depends(require("office"))])
    async def lagging() -> list[str]:
        return await bus.lagging() if start_bus else []

    for router in routers:
        app.include_router(router)
    return app
