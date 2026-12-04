from fastapi import FastAPI

from common.events import Bus
from common.service import create_service
from common.settings import Settings

# announce: importing it makes every changed lesson go out as an event.
from school import (
    announce,  # noqa: F401
    attendance,
    families,
    joining,
    reenrolment,
    setup_api,
    timetable_api,
)
from school.handlers import HANDLERS

ROUTERS = [setup_api.router, families.router, timetable_api.router, joining.router,
           reenrolment.router, attendance.router]
JOBS = [reenrolment.release_unanswered]


def create_app(settings: Settings, bus: Bus | None = None) -> FastAPI:
    return create_service(settings, bus, routers=ROUTERS, handlers=dict(HANDLERS),
                          jobs=list(JOBS))
