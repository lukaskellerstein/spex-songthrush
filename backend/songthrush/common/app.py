"""What every service has: its database, the event bus, health and the session check."""

import asyncio
import logging
from collections.abc import AsyncIterator, Callable, Mapping, Sequence
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, Response
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from songthrush.common import auth, peers
from songthrush.common.config import Settings
from songthrush.common.db import session_factory
from songthrush.common.events import Bus, Handler

JOB_SECONDS = 3600
log = logging.getLogger("songthrush.jobs")

# Work that follows from the passing of time. It must be safe to run again; do not commit.
Job = Callable[[Session], None]


def _run_job(sessions: sessionmaker[Session], job: Job) -> None:
    with sessions.begin() as db:
        job(db)


async def _every_hour(sessions: sessionmaker[Session], jobs: Sequence[Job]) -> None:
    while True:
        for job in jobs:
            try:
                await asyncio.to_thread(_run_job, sessions, job)
            except Exception:
                log.exception("a job failed, trying again later")
        await asyncio.sleep(JOB_SECONDS)


def create_app(
    service: str,
    settings: Settings,
    routers: Sequence[APIRouter] = (),
    subscriptions: Mapping[str, Handler] | None = None,
    jobs: Sequence[Job] = (),
) -> FastAPI:
    sessions = session_factory(settings.database_url)
    handlers = dict(subscriptions or {})
    if service != "identity":  # identity writes the revocations itself
        handlers[auth.SESSIONS_REVOKED] = auth.on_sessions_revoked
    bus = Bus(settings.nats_url, service, sessions, handlers) if settings.nats_url else None

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if bus:
            bus.start()
        timer = asyncio.create_task(_every_hour(sessions, jobs))
        yield
        timer.cancel()
        await asyncio.gather(timer, return_exceptions=True)
        if bus:
            await bus.stop()

    app = FastAPI(title=f"Songthrush {service}", lifespan=lifespan)
    app.state.settings = settings
    app.state.sessions = sessions
    app.state.service = service
    app.state.fetch = peers.fetch
    app.state.subscriptions = handlers
    app.state.jobs = list(jobs)

    base = APIRouter(prefix=f"/api/{service}")

    @base.get("/health")
    def health(response: Response) -> dict[str, str]:
        try:
            with sessions() as db:
                db.execute(text("select 1"))
            database = "ok"
        except Exception:
            database = "down"
        events = "off" if bus is None else "ok" if bus.ready else "down"
        healthy = database == "ok" and events != "down"
        if not healthy:
            response.status_code = 503
        return {
            "service": service,
            "status": "ok" if healthy else "unhealthy",
            "database": database,
            "events": events,
        }

    @base.get("/session")
    def session(principal: auth.Principal = Depends(auth.current)) -> dict[str, str]:
        return {"id": principal.id, "role": principal.role, "name": principal.name}

    app.include_router(base)
    for router in routers:
        app.include_router(router)
    return app
