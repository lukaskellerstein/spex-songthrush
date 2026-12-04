"""Entry point in the container: uvicorn messages.main:app"""

from common.events import NatsBus
from common.settings import Settings
from messages.app import create_app

settings = Settings.from_env("messages")
app = create_app(settings, NatsBus(settings.nats_url))
