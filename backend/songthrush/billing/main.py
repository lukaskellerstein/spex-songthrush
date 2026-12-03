from fastapi import FastAPI

from songthrush.billing import invoices, invoicing
from songthrush.billing.api import router
from songthrush.common.app import create_app
from songthrush.common.config import Settings
from songthrush.common.fields import BILLING_FACTS


def build(settings: Settings) -> FastAPI:
    return create_app(
        "billing",
        settings,
        routers=[router, invoices.router],
        subscriptions={BILLING_FACTS: invoicing.on_facts},
    )
