from fastapi import FastAPI

from songthrush.common.app import create_app
from songthrush.common.config import Settings
from songthrush.common.fields import ACCOUNT_REQUESTED
from songthrush.identity.accounts import on_account_requested
from songthrush.identity.api import router


def build(settings: Settings) -> FastAPI:
    return create_app(
        "identity",
        settings,
        routers=[router],
        subscriptions={ACCOUNT_REQUESTED: on_account_requested},
    )
