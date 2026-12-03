from fastapi import FastAPI

from songthrush_common.app import create_app

from . import api, privacy
from .config import Settings
from .handlers import SUBSCRIPTIONS
from .jobs import JOBS


def build_app(settings: Settings | None = None) -> FastAPI:
    return create_app(
        settings or Settings(),
        routers=[api.router, privacy.router],
        subscriptions=SUBSCRIPTIONS,
        jobs=JOBS,
    )
