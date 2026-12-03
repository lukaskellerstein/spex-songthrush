import pytest
from sqlalchemy import select

from app.db.models import ContactCopy, Message, shared
from app.events import privacy
from common import clock, testing
from tests.integration.test_notifications import cancel, cancelled, deliver, family, files

pytestmark = pytest.mark.integration


def test_erasure_removes_that_familys_rows_and_files_only(db, outbox):
    gone, stays = family(db), family(db)
    for number, ident in enumerate((gone, stays)):
        cancel(db, cancelled(ident, clock.today()), f"e{number}")
    deliver(db, outbox)
    assert len(files(outbox, "email")) == 4 and len(files(outbox, "sms")) == 2
    assert privacy.exporter(db)({"family_id": gone})["messages"]
    testing.deliver(
        db, shared, privacy.family_erased(str(outbox)), "family_erased", {"family_id": gone}
    )
    assert len(files(outbox, "email")) == 2 and len(files(outbox, "sms")) == 1
    with db.transaction() as session:
        assert {str(m.family_id) for m in session.scalars(select(Message))} == {stays}
        assert [str(c.family_id) for c in session.scalars(select(ContactCopy))] == [stays]
