from fastapi import FastAPI

from common.events import Bus
from common.service import create_service
from common.settings import Settings
from identity.api import router
from identity.handlers import handlers


def create_app(settings: Settings, bus: Bus | None = None) -> FastAPI:
    return create_service(settings, bus, routers=[router], handlers=handlers(settings.public_url))
