from fastapi import FastAPI

from common.events import Bus
from common.service import create_service
from common.settings import Settings
from messages.handlers import Messenger, handlers
from messages.transport import FileEmailSender, FileTextSender


def create_app(settings: Settings, bus: Bus | None = None) -> FastAPI:
    messenger = Messenger(
        FileEmailSender(settings.outbox_dir), FileTextSender(settings.outbox_dir)
    )
    app = create_service(settings, bus, handlers=handlers(messenger))
    app.state.messenger = messenger
    return app
