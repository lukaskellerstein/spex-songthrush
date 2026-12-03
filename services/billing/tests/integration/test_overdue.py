from datetime import timedelta

import pytest

from app.db.models import shared
from app.jobs import overdue
from common import clock, testing
from tests.shop import Shop

pytestmark = pytest.mark.integration


def test_one_reminder_then_a_block_that_payment_lifts(client, db, monkeypatch):
    shop = Shop(client, db)
    family, (child,) = shop.family()
    shop.enrol(family, child, shop.piano)
    shop.run()
    (invoice,) = shop.invoices(family)
    real = clock.now

    def on(days_after_due: int) -> int:
        monkeypatch.setattr(clock, "now", lambda: real() + timedelta(days=14 + days_after_due))
        with db.transaction() as session:
            return overdue.run(session)

    assert on(6) == 0
    assert on(7) == 1
    assert on(8) == 0
    assert len(testing.published(db, shared, "payment_reminder_due")) == 1
    assert testing.published(db, shared, "family_block_changed") == []
    on(30)
    on(31)
    (blocked,) = testing.published(db, shared, "family_block_changed")
    assert blocked == {"family_id": family, "blocked": True}
    office = testing.headers("office")
    assert [i["number"] for i in client.get("/unpaid", headers=office).json()] == [
        invoice["number"]
    ]
    shop.statement(f"7800;CZK;{invoice['variable_symbol']};A;x")
    changes = testing.published(db, shared, "family_block_changed")
    assert [c["blocked"] for c in changes] == [True, False]
