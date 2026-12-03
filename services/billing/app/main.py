from fastapi import FastAPI

from app.api import prices
from app.db.models import shared
from app.events import catalog
from common.app import create_app
from common.config import Settings, load_settings
from common.db import Database
from common.events import Bus


def build(settings: Settings, db: Database, *, start_bus: bool = True, public_key=None) -> FastAPI:
    bus = Bus(settings.service, db, shared, settings.nats_url)
    bus.on("school.teacher_changed")(catalog.teacher_changed)
    bus.on("school.course_changed")(catalog.course_changed)
    bus.on("school.term_changed")(catalog.term_changed)
    return create_app(
        settings, db, bus, [prices.router], start_bus=start_bus, public_key=public_key
    )


_settings = load_settings("billing")
app = build(_settings, Database(_settings.database_url))
