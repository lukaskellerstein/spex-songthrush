from fastapi import FastAPI

from billing import instruments, invoice_api, invoicing, pay, payments
from billing.handlers import HANDLERS
from common.events import Bus
from common.service import create_service
from common.settings import Settings

ROUTERS = [instruments.router, invoice_api.router, payments.router, pay.router]
JOBS = [invoicing.drafts_two_weeks_before, *payments.JOBS]


def create_app(settings: Settings, bus: Bus | None = None) -> FastAPI:
    return create_service(
        settings, bus, routers=ROUTERS, handlers=dict(HANDLERS), jobs=list(JOBS)
    )
