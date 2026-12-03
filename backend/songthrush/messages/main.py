from fastapi import FastAPI

from songthrush.common.app import create_app
from songthrush.common.config import Settings
from songthrush.common.fields import FAMILY_SAVED, MESSAGE_REQUESTED
from songthrush.messages import api, sending


def build(settings: Settings) -> FastAPI:
    messenger = sending.Messenger(settings)
    return create_app(
        "messages",
        settings,
        routers=[api.router],
        subscriptions={
            FAMILY_SAVED: sending.on_family_saved,
            MESSAGE_REQUESTED: messenger.on_requested,
        },
    )
