from fastapi import FastAPI

from songthrush_common.app import create_app

from . import api
from .config import Settings
from .email import make_sender
from .handlers import subscriptions
from .jobs import jobs
from .sms import make_sms_sender


def build_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    return create_app(
        settings,
        routers=[api.router],
        subscriptions=subscriptions(settings.public_url),
        jobs=jobs(make_sender(settings), make_sms_sender(settings)),
    )
