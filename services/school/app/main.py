from fastapi import FastAPI

from songthrush_common.app import create_app
from songthrush_common.client import ServiceClient

from . import (
    api,
    apply_api,
    concerts_api,
    family_api,
    lessons_api,
    makeups_api,
    numbers_api,
    office_api,
    privacy_api,
    reenrolment_api,
)
from .config import Settings
from .handlers import SUBSCRIPTIONS
from .jobs import jobs


def build_app(settings: Settings | None = None) -> FastAPI:
    routers = [
        api.router,
        apply_api.router,
        family_api.router,
        office_api.router,
        lessons_api.router,
        makeups_api.router,
        reenrolment_api.router,
        privacy_api.router,
        concerts_api.router,
        numbers_api.router,
    ]
    settings = settings or Settings()
    app = create_app(
        settings, routers=routers, subscriptions=SUBSCRIPTIONS, jobs=jobs(settings)
    )
    app.state.identity = ServiceClient(settings.identity_url, settings)
    app.state.billing = ServiceClient(settings.billing_url, settings)
    app.state.messages = ServiceClient(settings.messages_url, settings)
    return app
