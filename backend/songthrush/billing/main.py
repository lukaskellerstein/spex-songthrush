from fastapi import FastAPI

from songthrush.billing import (
    deposits,
    invoices,
    invoicing,
    pay,
    payments,
    payments_api,
    personal,
)
from songthrush.billing.api import router
from songthrush.billing.cards import FakeCardProvider
from songthrush.common.app import create_app
from songthrush.common.config import Settings
from songthrush.common.fields import BILLING_FACTS, FAMILY_DELETED, MONTH_CLOSED


def build(settings: Settings) -> FastAPI:
    cards = FakeCardProvider()  # a real card provider replaces it here
    app = create_app(
        "billing",
        settings,
        routers=[
            router,
            invoices.router,
            payments_api.router,
            deposits.router,
            pay.router,
            personal.router,
            cards.router,
        ],
        subscriptions={
            BILLING_FACTS: invoicing.on_facts,
            MONTH_CLOSED: pay.on_month_closed,
            FAMILY_DELETED: personal.on_family_deleted,
        },
        jobs=[payments.remind, payments.tell_debts, personal.drop_old_invoices],
    )
    app.state.cards = cards
    return app
