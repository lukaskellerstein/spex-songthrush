import uuid

from fastapi import FastAPI

from app.api import (
    applications,
    attendance,
    cancellations,
    continuation,
    families,
    lessons,
    makeup,
    privacy,
    public,
    setup,
    timetable,
)
from app.db import applications as joining
from app.db import continuation as continuations
from app.db import makeup as makeups
from app.db.models import shared
from app.events import applications as application_events
from app.events import audience, blocks, invoiced
from app.jobs import erasure
from common.app import Job, create_app
from common.config import Settings, load_settings
from common.db import Database
from common.events import Bus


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
    ]
    bus.on("identity.application_email_confirmed")(application_events.email_confirmed)

    def drop_unconfirmed() -> None:
        with db.transaction() as session:
            joining.drop_unconfirmed(session)

    bus.on("billing.family_block_changed")(blocks.family_block_changed)
    bus.on("billing.invoice_issued")(invoiced.invoice_issued)
    bus.reply("audience")(audience.replier(db))

    def report_expired() -> None:
        with db.transaction() as session:
            makeups.report_expired(session)

    def lapse() -> None:
        with db.transaction() as session:
            continuations.lapse(session)

    def balance(family_id: uuid.UUID) -> dict:
        return bus.request("billing", "family_balance", {"family_id": str(family_id)})

    jobs = [
        Job("erasure", lambda: erasure.run(db, balance), 3600),
        Job("lapse", lapse),
        Job("drop-unconfirmed", drop_unconfirmed, 3600),
        Job("makeup-expiry", report_expired),
    ]
    return create_app(
        settings, db, bus, routers, jobs=jobs, start_bus=start_bus, public_key=public_key
    )


_settings = load_settings("school")
app = build(_settings, Database(_settings.database_url))
