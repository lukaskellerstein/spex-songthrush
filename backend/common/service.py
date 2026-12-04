"""What every service has: its database, the event relay, health and the caller check."""

import asyncio
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from common.auth import Principal, require
from common.db import make_engine, make_sessions
from common.events import Bus, Handler, run_consumer, run_relay
from common.settings import Settings


def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.sessions() as session:
        yield session


signed_in = require()


def create_service(
    settings: Settings,
    bus: Bus | None = None,
    routers: list[APIRouter] | None = None,
    handlers: dict[str, Handler] | None = None,
) -> FastAPI:
    """Build a service. Without a bus (tests), no background tasks run."""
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
