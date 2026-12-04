"""Entry point in the container: uvicorn billing.main:app"""

from billing.app import create_app
from common.events import NatsBus
from common.settings import Settings

settings = Settings.from_env("billing")
app = create_app(settings, NatsBus(settings.nats_url))
