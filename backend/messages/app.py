from fastapi import FastAPI

from common.events import Bus
from common.service import create_service
from common.settings import Settings
from messages.api import router
from messages.handlers import Messenger, handlers
from messages.transport import FileEmailSender, FileTextSender


def create_app(settings: Settings, bus: Bus | None = None) -> FastAPI:
    messenger = Messenger(
        FileEmailSender(settings.outbox_dir), FileTextSender(settings.outbox_dir)
    )
    app = create_service(
        settings, bus, routers=[router], handlers=handlers(messenger, settings.public_url)
    )
    app.state.messenger = messenger
    return app
