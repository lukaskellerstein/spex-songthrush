from fastapi import FastAPI

from songthrush_common.app import create_app

from . import api, apply_api, family_api, office_api
from .config import Settings
from .handlers import SUBSCRIPTIONS
from .jobs import JOBS


def build_app(settings: Settings | None = None) -> FastAPI:
    routers = [api.router, apply_api.router, family_api.router, office_api.router]
    return create_app(
        settings or Settings(), routers=routers, subscriptions=SUBSCRIPTIONS, jobs=JOBS
    )
