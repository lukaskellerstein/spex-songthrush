import pytest
from sqlalchemy import text

from app.db.models import shared
from app.domain import journal
from common import testing
from tests.shop import Shop

pytestmark = pytest.mark.integration


def test_invoices_and_credit_notes_come_back_with_their_numbers(client, db):
    shop = Shop(client, db)
    family, (child,) = shop.family()
    shop.enrol(family, child, shop.piano)
    shop.run()
    office = testing.headers("office")
    (before,) = shop.invoices(family)
    note = {"amount": 100, "reason": "test"}
    assert client.post(
        f"/invoices/{before['id']}/credit-notes", json=note, headers=office
    ).is_success
    (before,) = shop.invoices(family)
    # An older backup: the invoice did not exist yet. Only the owner of the tables can do this.
    with db.transaction() as session:
        session.execute(text("SET LOCAL songthrush.retention = 'on'"))
        for table in ("credit_note", "invoice_line", "invoice", "credit_entry", "number_counter"):
            session.execute(text(f"TRUNCATE {table} CASCADE"))
        session.execute(shared.outbox.delete())
    for expected in (1, 0):
        with db.transaction() as session:
            assert journal.apply(session)["invoice"] == expected
    (after,) = shop.invoices(family)
    assert after == before
    # The school learns of it again.
    assert [x["number"] for x in testing.published(db, shared) if "enrolment_ids" in x] == [
        before["number"]
    ]
    other, (second,) = shop.family()
    shop.enrol(other, second, shop.piano)
    shop.run()
    assert shop.invoices(other)[0]["number"] > before["number"]
