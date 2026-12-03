from fastapi import FastAPI

from songthrush_common.app import create_app

from . import api, bank_api, card, card_api, family_api
from .config import Settings
from .handlers import SUBSCRIPTIONS
from .jobs import JOBS


def build_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    provider = card.make_provider(settings)
    app = create_app(
        settings,
        routers=[api.router, bank_api.router, family_api.router, card_api.router],
        subscriptions=SUBSCRIPTIONS,
        jobs=JOBS,
        csrf_exempt=[card_api.CALLBACK_PATH],
    )
    app.state.card = provider
    return app
