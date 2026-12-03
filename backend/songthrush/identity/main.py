from fastapi import FastAPI

from songthrush.common.app import create_app
from songthrush.common.config import Settings
from songthrush.common.fields import ACCOUNT_REQUESTED, FAMILY_ACCESS, FAMILY_DELETED
from songthrush.identity import accounts
from songthrush.identity.api import router


def build(settings: Settings) -> FastAPI:
    return create_app(
        "identity",
        settings,
        routers=[router],
        subscriptions={
            ACCOUNT_REQUESTED: accounts.on_account_requested,
            FAMILY_ACCESS: accounts.on_family_access,
            FAMILY_DELETED: accounts.on_family_deleted,
        },
    )
