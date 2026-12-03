from fastapi import FastAPI

from songthrush.common.app import create_app
from songthrush.common.config import Settings
from songthrush.common.fields import ACCOUNT_SAVED, BILLING_DEBT
from songthrush.school import (
    api,
    attendance,
    billing_feed,
    concerts,
    confirmation,
    download,
    families,
    joining,
    leaving,
    makeups,
    months,
    numbers,
    office_email,
    rentals,
    retention,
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
            billing_feed.router,
            rentals.router,
            months.router,
            numbers.router,
            download.router,
            concerts.router,
        ],
        jobs=[
            makeups.settle,
            confirmation.release,
            billing_feed.refresh,
            leaving.sync_all,
            retention.purge,
        ],
        subscriptions={
            ACCOUNT_SAVED: teachers.on_account_saved,
            BILLING_DEBT: makeups.on_debt,
        },
    )
