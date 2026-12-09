import uuid
from datetime import datetime

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.api import (
    applications,
    attendance,
    cancellations,
    concerts,
    continuation,
    families,
    lessons,
    makeup,
    privacy,
    public,
    reports,
    setup,
    summer,
    timetable,
)
from app.db import applications as joining
from app.db import continuation as continuations
from app.db import makeup as makeups
from app.db.models import shared
from app.domain import journal, locks
from app.events import applications as application_events
from app.events import audience, blocks, freeze, invoiced
from app.events import summer as summer_events
from app.jobs import erasure
from app.jobs import summer as summer_jobs
from common.app import Job, create_app
from common.config import Settings, load_settings
from common.db import Database
from common.events import Bus
from common.web import ApiError, error_response


def build(settings: Settings, db: Database, *, start_bus: bool = True, public_key=None) -> FastAPI:
    bus = Bus(settings.service, db, shared, settings.nats_url)
    routers = [
        setup.router,
        families.router,
        timetable.router,
        attendance.router,
        lessons.router,
        cancellations.router,
        applications.router,
        public.router,
        makeup.router,
        continuation.router,
        privacy.router,
        reports.router,
        concerts.router,
        summer.router,
    ]
    bus.on("billing.summer_paid")(summer_events.paid)
    bus.on("billing.summer_payment_failed")(summer_events.payment_failed)
    bus.on("billing.summer_refunded")(summer_events.refunded)
    bus.reply("summer_hold")(summer_events.hold_replier(db))
    bus.reply("confirm_signup")(summer_events.signup_replier(db))
    bus.on("identity.application_email_confirmed")(application_events.email_confirmed)

    def drop_unconfirmed() -> None:
        with db.transaction() as session:
            joining.drop_unconfirmed(session)

    bus.on("billing.family_block_changed")(blocks.family_block_changed)
    bus.on("billing.invoice_issued")(invoiced.invoice_issued)
    bus.reply("audience")(audience.replier(db))
    bus.reply("freeze_month")(freeze.freezer(db))

    def report_expired() -> None:
        with db.transaction() as session:
            makeups.report_expired(session)

    def lapse() -> None:
        with db.transaction() as session:
            continuations.lapse(session)

    def balance(family_id: uuid.UUID) -> dict:
        return bus.request("billing", "family_balance", {"family_id": str(family_id)})

    def paid_before(course_id: uuid.UUID, at: datetime) -> list[dict]:
        question = {"course_id": str(course_id), "at": at.isoformat()}
        return bus.request("billing", "summer_paid_before", question)["payments"]

    def tidy_summer() -> None:
        with db.transaction() as session:
            summer_jobs.tidy(session)

    jobs = [
        Job("summer-decision", lambda: summer_jobs.decide(db, paid_before), 10),
        Job("summer-tidy", tidy_summer, 3600),
        Job("erasure", lambda: erasure.run(db, balance), 3600),
        Job("lapse", lapse),
        Job("drop-unconfirmed", drop_unconfirmed, 3600),
        Job("makeup-expiry", report_expired),
    ]
    app = create_app(
        settings, db, bus, routers, jobs=jobs, start_bus=start_bus, public_key=public_key
    )

    @app.exception_handler(DBAPIError)
    async def locked_month(_: Request, error: DBAPIError) -> JSONResponse:
        if locks.is_locked_error(error):
            return error_response(ApiError(423, "month_locked"))
        if isinstance(error, IntegrityError):
            return error_response(ApiError(409, "conflict"))
        raise error

    return app


_settings = load_settings("school")
journal.DIRECTORY = f"{_settings.journal_dir}/school"
app = build(_settings, Database(_settings.database_url))
