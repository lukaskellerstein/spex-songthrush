from fastapi import FastAPI

from songthrush_common.app import create_app

from . import api
from .config import Settings
from .email import make_sender
from .handlers import subscriptions
from .jobs import JOBS


def build_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    return create_app(
        settings,
        routers=[api.router],
        subscriptions=subscriptions(make_sender(settings), settings.public_url),
        jobs=JOBS,
    )
