from fastapi import FastAPI

from songthrush_common.app import create_app
from songthrush_common.client import ServiceClient

from . import api, bank_api, card, card_api, family_api, instruments_api, pay_api, privacy
from .config import Settings
from .handlers import SUBSCRIPTIONS
from .jobs import jobs


def build_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    provider = card.make_provider(settings)
    app = create_app(
        settings,
        routers=[
            api.router,
            bank_api.router,
            instruments_api.router,
            pay_api.router,
            family_api.router,
            card_api.router,
            privacy.router,
        ],
        subscriptions=SUBSCRIPTIONS,
        jobs=jobs(settings),
        csrf_exempt=[card_api.CALLBACK_PATH],
    )
    app.state.card = provider
    # Closing a month reads all its lessons: more time than for other calls.
    app.state.school = ServiceClient(settings.school_url, settings, timeout=30)
    return app
