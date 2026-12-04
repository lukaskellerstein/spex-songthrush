"""Entry point in the container: uvicorn identity.main:app"""

from common.events import NatsBus
from common.settings import Settings
from identity.app import create_app

settings = Settings.from_env("identity")
app = create_app(settings, NatsBus(settings.nats_url))
