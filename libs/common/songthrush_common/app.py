"""`create_app`: what every service is made of."""

import logging
from collections.abc import Iterable, Sequence
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.routing import APIRoute, iter_route_contexts
from sqlalchemy import text

from .auth import ACCESS_MARK, public
from .config import Settings
from .consumer import Subscription, durable_name
from .csrf import CsrfMiddleware
from .db import Database
from .errors import install_error_handlers
from .migrations import run_migrations
from .scheduler import Job, Scheduler
from .worker import EventWorker


def _declares_access(dependant) -> bool:
    return any(
        hasattr(child.call, ACCESS_MARK) or _declares_access(child)
        for child in dependant.dependencies
    )


def check_access_declared(app: FastAPI) -> None:
    """Refuse to run with an endpoint that does not say who may call it."""
    for route in iter_route_contexts(app.routes):
        if not isinstance(route.original_route, APIRoute):
            raise RuntimeError(f"route {route.path!r} cannot declare access; use an API route")
        if not _declares_access(route.dependant):
            raise RuntimeError(
                f"endpoint {sorted(route.methods)} {route.path} declares no access: "
                "add require(...), require_service or public"
            )


def create_app(
    settings: Settings,
    *,
    routers: Iterable[APIRouter] = (),
    subscriptions: Sequence[Subscription] = (),
    jobs: Sequence[Job] = (),
    csrf_exempt: Iterable[str] = (),
) -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("alembic").setLevel(logging.WARNING)

    names = [durable_name(settings.service_name, s.event_type) for s in subscriptions]
    if len(names) != len(set(names)):
        raise RuntimeError("one subscription per event type")

    db = Database(settings.database_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        check_access_declared(app)
        await run_in_threadpool(run_migrations, settings.database_url, settings.migrations_dir)
        worker = EventWorker(db, settings.nats_url, settings.service_name, subscriptions)
        scheduler = Scheduler(db, jobs)
        worker.start()
        scheduler.start()
        try:
            yield
        finally:
            await run_in_threadpool(scheduler.stop)
            await run_in_threadpool(worker.stop)
            db.dispose()

    app = FastAPI(
        title=f"songthrush-{settings.service_name}",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        redirect_slashes=False,
    )
    app.state.settings = settings
    app.state.db = db
    install_error_handlers(app)
    app.add_middleware(CsrfMiddleware, exempt=csrf_exempt)

    @app.get("/health", dependencies=[Depends(public)])
    def health():
        with db.engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"status": "ok"}

    for router in routers:
        app.include_router(router)
    check_access_declared(app)
    return app
