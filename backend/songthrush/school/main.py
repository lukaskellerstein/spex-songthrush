from fastapi import FastAPI

from songthrush.common.app import create_app
from songthrush.common.config import Settings
from songthrush.common.fields import ACCOUNT_SAVED
from songthrush.school import (
    api,
    attendance,
    confirmation,
    families,
    joining,
    makeups,
    office_email,
    teachers,
    timetable,
)


def build(settings: Settings) -> FastAPI:
    return create_app(
        "school",
        settings,
        routers=[
            api.router,
            families.router,
            teachers.router,
            timetable.router,
            office_email.router,
            joining.router,
            attendance.router,
            makeups.router,
            confirmation.router,
        ],
        jobs=[makeups.settle, confirmation.release],
        subscriptions={ACCOUNT_SAVED: teachers.on_account_saved},
    )
