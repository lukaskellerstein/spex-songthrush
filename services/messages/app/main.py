from fastapi import FastAPI

from app.adapters.email import FileEmailSender
from app.adapters.sms import FileSmsSender
from app.api import announcements, messages, preferences, system
from app.db.models import shared
from app.domain.send import deliver_pending, writers
from app.events import billing, families, lessons, offers, privacy, signin, summer
from common.app import Job, create_app
from common.config import Settings, load_settings
from common.db import Database
from common.events import Bus


def build(settings: Settings, db: Database, *, start_bus: bool = True, public_key=None) -> FastAPI:
    bus = Bus(settings.service, db, shared, settings.nats_url)
    email = FileEmailSender(settings.outbox_dir)
    sms = FileSmsSender(settings.outbox_dir)
    invoice_issued, reminder_due = billing.handlers(settings.public_url)
    bus.on("billing.invoice_issued")(invoice_issued)
    bus.on("billing.payment_reminder_due")(reminder_due)
    booked, refused, cancelled = summer.handlers(settings.public_url)
    bus.on("school.summer_booked")(booked)
    bus.on("school.summer_booking_refused")(refused)
    bus.on("school.summer_course_cancelled")(cancelled)
    bus.on("school.lessons_cancelled")(lessons.cancelled)
    bus.on("school.makeup_booked")(lessons.makeup_booked)
    bus.on("identity.signin_link_requested")(signin.handler(email))
    bus.on("school.family_changed")(families.family_changed)
    bus.on("school.place_offered")(offers.handler(settings.public_url))
    jobs = [Job("deliver", lambda: deliver_pending(db, writers(email, sms)), 1)]
    bus.on("school.family_erased")(privacy.family_erased(settings.outbox_dir))
    bus.reply("export_family")(privacy.exporter(db))

    def forget() -> None:
        with db.transaction() as session:
            privacy.purge(session, settings.outbox_dir)

    jobs.append(Job("retention", forget, 3600))
    routers = [preferences.router, announcements.router, messages.router, system.router]
    return create_app(
        settings, db, bus, routers, jobs=jobs, start_bus=start_bus, public_key=public_key
    )


_settings = load_settings("messages")
app = build(_settings, Database(_settings.database_url))
