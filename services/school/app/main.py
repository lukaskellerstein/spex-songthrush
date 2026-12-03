from fastapi import FastAPI

from app.api import cancellations, families, lessons, setup, timetable
from app.db.models import shared
from common.app import create_app
from common.config import Settings, load_settings
from common.db import Database
from common.events import Bus


def build(settings: Settings, db: Database, *, start_bus: bool = True, public_key=None) -> FastAPI:
    bus = Bus(settings.service, db, shared, settings.nats_url)
    routers = [
        setup.router,
        families.router,
        timetable.router,
        lessons.router,
        cancellations.router,
    ]
    return create_app(settings, db, bus, routers, start_bus=start_bus, public_key=public_key)


_settings = load_settings("school")
app = build(_settings, Database(_settings.database_url))
