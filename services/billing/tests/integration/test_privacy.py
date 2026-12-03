from datetime import timedelta

import pytest
from sqlalchemy import select

from app.db.models import FamilyCopy, Invoice, StatementRow
from app.events import privacy
from common import clock
from tests.shop import Shop

pytestmark = pytest.mark.integration


def test_erasure_keeps_invoices_ten_years_and_bank_text_one(client, db, monkeypatch):
    shop = Shop(client, db)
    family, (child,) = shop.family()
    shop.enrol(family, child, shop.piano)
    shop.run()
    (invoice,) = shop.invoices(family)
    assert privacy.balance_replier(db)({"family_id": family}) == {"owed": "7800", "credit": 0}
    shop.statement(f"7800;CZK;{invoice['variable_symbol']};Matched;m", "1;CZK;;Stranger;secret")
    exported = privacy.exporter(db)({"family_id": family})
    assert exported["invoices"][0]["number"] == invoice["number"] and exported["payments"]
    shop.deliver(privacy.family_erased, "family_erased", family_id=family)
    with db.transaction() as session:
        assert session.get(FamilyCopy, family) is None
        assert session.scalar(select(Invoice)) is not None
    real = clock.now

    def purge_after(days: int) -> tuple[set[str], bool]:
        monkeypatch.setattr(clock, "now", lambda: real() + timedelta(days=days))
        with db.transaction() as session:
            privacy.purge(session)
        with db.transaction() as session:
            names = set(session.scalars(select(StatementRow.account_name)))
            return names, session.scalar(select(Invoice)) is not None

    assert purge_after(364) == ({"Matched", "Stranger"}, True)
    assert purge_after(366) == ({"Matched", ""}, True)
    assert purge_after(365 * 11) == (set() | {""}, False)
