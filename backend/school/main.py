"""Entry point in the container: uvicorn school.main:app"""

from common.events import NatsBus
from common.settings import Settings
from school.app import create_app

settings = Settings.from_env("school")
app = create_app(settings, NatsBus(settings.nats_url))
