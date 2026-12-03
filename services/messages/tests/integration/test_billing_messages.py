import pytest

from app.db.models import Preference, shared
from app.events import billing
from common import testing
from tests.integration.test_notifications import deliver, family, files

pytestmark = pytest.mark.integration


def test_invoices_and_reminders_are_sent_even_with_everything_off(db, outbox):
    ident = family(db)
    with db.transaction() as session:
        for topic in ("invoice", "reminder", "announcement"):
            session.add(Preference(family_id=ident, topic=topic, on=False))
    data = {
        "number": "2026-0001",
        "family_id": ident,
        "total": 7800,
        "amount": "7800",
        "due_on": "2026-09-01",
        "variable_symbol": "20260001",
    }
    invoice_issued, reminder_due = billing.handlers("http://example.test")
    testing.deliver(db, shared, invoice_issued, "invoice_issued", data)
    testing.deliver(db, shared, reminder_due, "payment_reminder_due", data)
    deliver(db, outbox)
    texts = [f.read_text() for f in files(outbox, "email")]
    assert len(texts) == 4 and all("20260001" in t for t in texts)
