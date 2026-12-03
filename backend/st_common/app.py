"""What every service's FastAPI app shares."""
import asyncio
import logging
import os
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import events
from .db import Database
from .errors import ApiError

log = logging.getLogger("service")


def _session(request: Request):
    with request.app.state.db.session() as s:
        yield s


# scope="function": commit before the response leaves, so "saved" is true.
Db = Annotated[Session, Depends(_session, scope="function")]


def _error(code: str, status: int, **params) -> JSONResponse:
    return JSONResponse({"code": code, "params": params}, status_code=status)


async def _jobs(db: Database, jobs) -> None:
    while True:
        for job in (events.purge_old, *jobs):
            try:
                def run(job=job):
                    with db.session() as s:
                        job(s)

                await asyncio.to_thread(run)
            except Exception:
                log.exception("job %s failed", getattr(job, "__name__", job))
        await asyncio.sleep(3600)


async def _ticks(ticker) -> None:
    while True:
        try:
            await asyncio.to_thread(ticker)
        except Exception:
            log.exception("background work failed")
        await asyncio.sleep(1)


def create_app(name: str, db: Database, routers, handlers: dict, jobs=(), tickers=()) -> FastAPI:
    nats_url = os.environ.get("NATS_URL")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        tasks = []
        if nats_url:  # absent in tests
            tasks.append(asyncio.create_task(events.run_bus(db, name, handlers, nats_url)))
            tasks.append(asyncio.create_task(_jobs(db, jobs)))
            tasks.extend(asyncio.create_task(_ticks(t)) for t in tickers)
        yield
        for t in tasks:
            t.cancel()

    app = FastAPI(title=f"Songthrush {name}", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.db = db
    app.state.handlers = handlers

    @app.exception_handler(ApiError)
    async def api_error(request, exc: ApiError):
        return _error(exc.code, exc.status, **exc.params)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc: RequestValidationError):
        fields = sorted({str(e["loc"][-1]) for e in exc.errors()})
        return _error("invalid", 422, fields=", ".join(fields))

    @app.exception_handler(IntegrityError)
    async def conflict(request, exc: IntegrityError):
        log.warning("integrity error: %s", exc.orig)
        return _error("conflict", 409)

    @app.get("/health")
    def health():
        return {"ok": True}

    for router in routers:
        app.include_router(router)
    return app


def database_from_env(base) -> Database:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    db = Database(os.environ["DATABASE_URL"])
    db.create(base)
    return db
