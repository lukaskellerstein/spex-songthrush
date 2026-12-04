"""What every service has: its database, the event relay, health and the caller check."""

import asyncio
import logging
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from common.auth import Principal, require
from common.db import Sessions, make_engine, make_sessions
from common.events import Bus, Handler, forget_sent, run_consumer, run_relay
from common.settings import Settings


def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.sessions() as session:
        yield session


signed_in = require()
Job = Callable[[Session], None]


def run_jobs(sessions: Sessions, jobs: list[Job]) -> None:
    """Run the date-based work. Every job may run many times and does its work once."""
    for job in jobs:
        try:
            with sessions.begin() as session:
                job(session)
        except Exception:
            logging.getLogger("jobs").exception("job %s failed", job.__name__)


async def run_jobs_forever(sessions: Sessions, jobs: list[Job]) -> None:
    while True:
        await asyncio.to_thread(run_jobs, sessions, jobs)
        await asyncio.sleep(60)


def create_service(
    settings: Settings,
    bus: Bus | None = None,
    routers: list[APIRouter] | None = None,
    handlers: dict[str, Handler] | None = None,
    jobs: list[Job] | None = None,
) -> FastAPI:
    """Build a service. Without a bus (tests), no background tasks run."""
    jobs = [*(jobs or []), forget_sent]
    engine = make_engine(settings.database_url)
    sessions = make_sessions(engine)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        tasks = []
        if bus is not None:
            tasks.append(asyncio.create_task(run_relay(sessions, bus)))
            if handlers:
                tasks.append(
                    asyncio.create_task(run_consumer(sessions, bus, settings.service, handlers))
                )
            tasks.append(asyncio.create_task(run_jobs_forever(sessions, jobs)))
        yield
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        if bus is not None:
            await bus.close()
        engine.dispose()

    app = FastAPI(title=f"Songthrush {settings.service}", lifespan=lifespan)
    app.state.settings = settings
    app.state.sessions = sessions
    app.state.handlers = handlers or {}
    app.state.jobs = jobs

    @app.get("/health")
    def health() -> dict[str, str]:
        with sessions() as session:
            session.execute(text("SELECT 1"))
        return {"service": settings.service, "status": "ok"}

    @app.get("/whoami")
    def whoami(principal: Principal = Depends(signed_in)) -> dict[str, str]:
        return {"id": principal.id, "role": principal.role, "service": settings.service}

    for router in routers or []:
        app.include_router(router)
    return app
