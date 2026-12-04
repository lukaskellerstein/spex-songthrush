from fastapi import FastAPI

from billing.handlers import HANDLERS
from common.events import Bus
from common.service import create_service
from common.settings import Settings


def create_app(settings: Settings, bus: Bus | None = None) -> FastAPI:
    return create_service(settings, bus, handlers=dict(HANDLERS))
