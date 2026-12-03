"""The frame every service shares: events, a once-a-day job, health."""
import asyncio
import logging
import os
from collections.abc import Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from . import clock, events
from .config import auth_secret, env
from .db import init_db, session

log = logging.getLogger("app")


async def _daily(job: Callable | None) -> None:
    """Run the job once for each calendar day, also after the computer was switched off."""
    done = None
    while True:
        try:
            if done != clock.today():
                day = clock.today()

                def run() -> None:
                    events.purge_old()
                    if job:
                        with session() as db:
                            job(db, day)
                            db.commit()

                await asyncio.to_thread(run)
                done = day
        except Exception:
            log.exception("the daily job failed; trying again")
        await asyncio.sleep(600)


def create_app(service: str, base, routers, handlers=None, daily_job=None) -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        auth_secret()  # fail at start, not at the first request
        init_db(base)
        bus = events.Bus(service, env("NATS_URL"), handlers or {})
        await bus.start()
        daily = asyncio.create_task(_daily(daily_job))
        yield
        daily.cancel()
        await bus.stop()

    docs = os.environ.get("API_DOCS") == "1"
    app = FastAPI(title=f"Songthrush {service}", lifespan=lifespan,
                  docs_url="/docs" if docs else None, redoc_url=None,
                  openapi_url="/openapi.json" if docs else None)

    @app.get("/health")
    def health() -> dict:
        with session() as db:
            db.execute(text("SELECT 1"))
        return {"status": "ok"}

    @app.exception_handler(IntegrityError)
    def duplicate(request, error: IntegrityError) -> JSONResponse:
        log.warning("refused by the database: %s", error.orig)
        return JSONResponse({"detail": {"code": "duplicate", "params": {}}}, status_code=409)

    for router in routers:
        app.include_router(router)
    return app
