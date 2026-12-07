from fastapi import FastAPI

from common.events import Bus
from common.service import create_service
from common.settings import Settings

# announce: importing it makes every changed lesson go out as an event.
from school import (
    announce,  # noqa: F401
    attendance,
    broadcast,
    concerts,
    families,
    joining,
    makeups,
    numbers,
    personal,
    reenrolment,
    setup_api,
    summer,
    timetable_api,
)
from school.handlers import HANDLERS

ROUTERS = [setup_api.router, families.router, timetable_api.router, joining.router,
           reenrolment.router, attendance.router,
           makeups.router, broadcast.router, numbers.router, personal.router, concerts.router,
           summer.router]
JOBS = [reenrolment.release_unanswered, makeups.money_back_at_term_end,
        personal.delete_old_families, concerts.keep_clear, summer.forget_unpaid,
        summer.cancel_small_courses]


def create_app(settings: Settings, bus: Bus | None = None) -> FastAPI:
    return create_service(settings, bus, routers=ROUTERS, handlers=dict(HANDLERS),
                          jobs=list(JOBS))
