from fastapi import FastAPI

from billing import instruments, invoice_api, invoicing, pay, payments, personal, summer
from billing.handlers import HANDLERS
from common.events import Bus
from common.service import create_service
from common.settings import Settings

ROUTERS = [instruments.router, invoice_api.router, payments.router, pay.router, personal.router,
           summer.router]
JOBS = [invoicing.drafts_two_weeks_before, *payments.JOBS, personal.delete_old_invoices,
        summer.forget_unpaid]


def create_app(settings: Settings, bus: Bus | None = None) -> FastAPI:
    handlers = {**HANDLERS, "family.deleted": personal.family_deleted,
                **summer.HANDLERS}
    return create_service(settings, bus, routers=ROUTERS, handlers=handlers, jobs=list(JOBS))
