import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.adapters.email import FileEmailSender
from app.adapters.sms import FileSmsSender
from app.db.models import Message, Preference, shared
from app.domain.send import deliver_pending, writers
from app.events import families, lessons
from common import clock, testing

pytestmark = pytest.mark.integration


def family(db, language="cs") -> str:
    ident = str(uuid.uuid4())
    contacts = [
        {"name": "A", "email": f"a-{ident[:6]}@example.test", "phone": "+420111222333"},
        {"name": "B", "email": f"b-{ident[:6]}@example.test", "phone": ""},
    ]
    data = {"family_id": ident, "language": language, "contacts": contacts}
    testing.deliver(db, shared, families.family_changed, "family_changed", data)
    return ident


def cancelled(family_id: str, day) -> dict:
    return {
        "by": "teacher",
        "same_day": day == clock.today(),
        "families": [family_id],
        "lessons": [
            {
                "lesson_id": str(uuid.uuid4()),
                "day": str(day),
                "start": "15:00",
                "course_cs": "Klavír",
                "course_en": "Piano",
                "teacher": "Učitelka",
                "students": [{"family_id": family_id, "name": "Anička"}],
            }
        ],
    }


def deliver(db, outbox) -> None:
    deliver_pending(db, writers(FileEmailSender(str(outbox)), FileSmsSender(str(outbox))))


def files(outbox, kind):
    return sorted((outbox / kind).glob("*")) if (outbox / kind).exists() else []


def cancel(db, data, event_id):
    testing.deliver(db, shared, lessons.cancelled, "lessons_cancelled", data, event_id=event_id)


def test_text_message_only_for_a_cancellation_on_the_same_day(db, outbox):
    ident = family(db)
    cancel(db, cancelled(ident, clock.today() + timedelta(days=1)), "e1")
    deliver(db, outbox)
    assert len(files(outbox, "email")) == 2 and files(outbox, "sms") == []
    cancel(db, cancelled(ident, clock.today()), "e2")
    deliver(db, outbox)
    (sms,) = files(outbox, "sms")  # only the contact with a phone number
    assert "15:00" in sms.read_text() and "Anička" in sms.read_text()


def test_redelivery_writes_one_file_and_choices_are_respected(db, outbox):
    ident = family(db, "en")
    with db.transaction() as session:
        session.add(Preference(family_id=ident, topic="cancellation_email", on=False))
    data = cancelled(ident, clock.today())
    cancel(db, data, "e1")
    cancel(db, data, "e1")
    deliver(db, outbox)
    assert files(outbox, "email") == [] and len(files(outbox, "sms")) == 1
    assert "cancelled" in files(outbox, "sms")[0].read_text()


def test_a_failure_is_stored_and_can_be_sent_again(db, outbox, client):
    ident = family(db)
    cancel(db, cancelled(ident, clock.today() + timedelta(days=1)), "e1")
    (outbox / "email").write_text("a file where the folder should be")
    deliver(db, outbox)
    office = testing.headers("office")
    failed = client.get("/messages?state=failed", headers=office).json()
    assert len(failed) == 2 and failed[0]["error"]
    (outbox / "email").unlink()
    for message in failed:
        assert client.post(f"/messages/{message['id']}/retry", headers=office).status_code == 200
    deliver(db, outbox)
    assert len(files(outbox, "email")) == 2
    with db.transaction() as session:
        assert {m.state for m in session.scalars(select(Message))} == {"written"}


def test_a_message_waiting_while_the_service_was_down_is_written_later(db, outbox):
    ident = family(db)
    cancel(db, cancelled(ident, clock.today() + timedelta(days=1)), "e1")
    # Nothing delivered yet: the row is in the database and survives a restart.
    assert files(outbox, "email") == []
    deliver(db, outbox)
    assert len(files(outbox, "email")) == 2


def test_parent_reads_and_changes_choices(client, db):
    ident = family(db)
    parent = testing.headers("parent", family_id=ident)
    before = client.get("/my/preferences", headers=parent).json()
    assert before["offer"] is True and "invoice" not in before
    after = client.put("/my/preferences", json={"offer": False}, headers=parent).json()
    assert after["offer"] is False and after["announcement"] is True
    assert client.put("/my/preferences", json={"invoice": False}, headers=parent).status_code == 400
    assert client.get("/my/preferences", headers=testing.headers("office")).status_code == 403
