from fastapi import FastAPI

from app.adapters.card import FakeCardProvider
from app.api import cards, instruments, invoices, months, prices, reports, statements
from app.db.models import shared
from app.domain import journal
from app.events import catalog, copies, money_back, privacy
from app.jobs import overdue
from common.app import Job, create_app
from common.config import Settings, load_settings
from common.db import Database
from common.events import Bus


def build(settings: Settings, db: Database, *, start_bus: bool = True, public_key=None) -> FastAPI:
    bus = Bus(settings.service, db, shared, settings.nats_url)
    bus.on("school.teacher_changed")(catalog.teacher_changed)
    bus.on("school.course_changed")(catalog.course_changed)
    bus.on("school.term_changed")(catalog.term_changed)
    bus.on("school.family_changed")(copies.family_changed)
    bus.on("school.enrolment_changed")(copies.enrolment_changed)
    bus.on("school.makeup_expired")(money_back.makeup_expired)

    bus.on("school.family_erased")(privacy.family_erased)
    bus.reply("export_family")(privacy.exporter(db))
    bus.reply("family_balance")(privacy.balance_replier(db))

    def forget() -> None:
        with db.transaction() as session:
            privacy.purge(session)

    def remind() -> None:
        with db.transaction() as session:
            overdue.run(session)

    app = create_app(
        settings,
        db,
        bus,
        [
            prices.router,
            invoices.router,
            statements.router,
            cards.router,
            instruments.router,
            months.router,
            reports.router,
        ],
        jobs=[Job("overdue", remind), Job("retention", forget, 3600)],
        # The pretend provider's own page posts plain forms, as a real one's would.
        csrf_exempt=("/test-card/",),
        start_bus=start_bus,
        public_key=public_key,
    )
    app.state.cards = FakeCardProvider()
    return app


_settings = load_settings("billing")
journal.DIRECTORY = f"{_settings.journal_dir}/billing"
app = build(_settings, Database(_settings.database_url))
