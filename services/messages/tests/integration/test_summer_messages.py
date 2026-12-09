"""The emails the owners asked for: when a place is booked and when the course is cancelled."""

import uuid

import pytest

from app.db.models import Preference, shared
from app.events import summer
from common import testing
from tests.integration.test_notifications import deliver, family, files

pytestmark = pytest.mark.integration

booked, refused, cancelled = summer.handlers("http://example.test")
COURSE = {
    "name_cs": "Letní kurz",
    "name_en": "Summer course",
    "first_day": "2027-07-12",
    "last_day": "2027-07-16",
}


def booked_data(ident: str) -> dict:
    return COURSE | {
        "booking_id": str(uuid.uuid4()),
        "payment_id": str(uuid.uuid4()),
        "family_id": ident,
        "child": "Anička",
        "start": "09:00",
        "end": "12:00",
        "room": "Sál",
        "amount": 3000,
        "decide_on": "2027-07-05",
    }


def emails(db, outbox) -> list[str]:
    deliver(db, outbox)
    return [f.read_text() for f in files(outbox, "email")]


@pytest.mark.parametrize(
    "language, words",
    [("cs", ("Letní kurz", "Zaplaceno kartou")), ("en", ("Summer course", "Paid by card"))],
)
def test_booking_is_confirmed_once_to_each_parent(db, outbox, language, words):
    data = booked_data(family(db, language))
    for _ in range(2):
        testing.deliver(db, shared, booked, "summer_booked", data)
    texts = emails(db, outbox)
    assert len(texts) == 2  # two parents, once each
    for expected in (*words, "Anička", "12. 7. 2027", "09:00–12:00", "Sál", "3000", "5. 7. 2027"):
        assert expected in texts[0], expected


def test_one_cancellation_per_parent_names_every_child_and_amount(db, outbox):
    ident = family(db)
    children = [{"name": "Anička", "amount": 3000}, {"name": "Bedřich", "amount": 3500}]
    data = COURSE | {
        "course_id": str(uuid.uuid4()),
        "families": [{"family_id": ident, "children": children}],
    }
    for _ in range(2):
        testing.deliver(db, shared, cancelled, "summer_course_cancelled", data)
    texts = emails(db, outbox)
    assert len(texts) == 2
    assert "Anička: 3000 Kč" in texts[0] and "Bedřich: 3500 Kč" in texts[0]


def test_a_payment_that_got_no_place_is_explained(db, outbox):
    data = booked_data(family(db, "en")) | {"reason": "no_place"}
    testing.deliver(db, shared, refused, "summer_booking_refused", data)
    texts = emails(db, outbox)
    assert len(texts) == 2 and "goes back to your card" in texts[0]


def test_a_family_may_switch_them_off(db, outbox):
    ident = family(db)
    with db.transaction() as session:
        session.add(Preference(family_id=uuid.UUID(ident), topic="summer_booked", on=False))
    testing.deliver(db, shared, booked, "summer_booked", booked_data(ident))
    assert emails(db, outbox) == []
