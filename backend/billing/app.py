from fastapi import FastAPI

from billing import instruments
from billing.handlers import HANDLERS
from common.events import Bus
from common.service import create_service
from common.settings import Settings

ROUTERS = [instruments.router]


def create_app(settings: Settings, bus: Bus | None = None) -> FastAPI:
    return create_service(settings, bus, routers=ROUTERS, handlers=dict(HANDLERS))
