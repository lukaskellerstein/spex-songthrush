"""A family with a long unpaid invoice gets no place in a coming term (002)."""

from datetime import timedelta

import pytest

from app.db import continuation
from app.db.models import shared
from app.events import blocks
from common import clock, testing
from tests.integration.test_continuation import Case
from tests.integration.test_joining import act, apply, individual_offer, listed
from tests.integration.test_joining import confirm as open_the_link
from tests.school import OFFICE, School, monday

pytestmark = pytest.mark.integration


def hold(db, family_id: str, blocked: bool = True) -> None:
    """What billing tells the school when the 30th day comes, or the money."""
    data = {"family_id": family_id, "blocked": blocked}
    testing.deliver(db, shared, blocks.family_block_changed, "family_block_changed", data)


def confirm(client, enrolment: dict, headers) -> dict:
    return client.post(f"/enrolments/{enrolment['id']}/confirm", headers=headers).json()


def test_neither_parent_nor_office_can_confirm_for_a_blocked_family(client, db):
    case = Case(client, db)
    family = case.parents[0]
    case.open()
    held, free = case.offered(0), case.offered(1)
    hold(db, held["family_id"])

    for headers in (family, OFFICE):
        assert confirm(client, held, headers)["code"] == "family_held_back"
    assert case.offered(0)["state"] == "awaiting_confirmation"
    assert confirm(client, held, case.parents[1]).get("code") == "not_found"
    assert confirm(client, free, case.parents[1])["state"] == "active"


def test_every_child_of_the_family_is_covered_and_places_are_still_reserved(client, db):
    case = Case(client, db)
    now = f"/enrolments?term_id={case.school.term}"
    family_id = client.get(now, headers=case.parents[0]).json()[0]["family_id"]
    sibling = case.school.post(
        "/students", family_id=family_id, name="Sourozenec", birth_date="2019-01-01"
    )["id"]
    case.school.post("/enrolments", **case.school.lesson_request(sibling, "17:00"))
    hold(db, family_id)

    assert case.open()["offered"] == 3
    found = client.get(f"/enrolments?term_id={case.next}", headers=case.parents[0]).json()
    assert [e["state"] for e in found] == ["awaiting_confirmation"] * 2
    for enrolment in found:
        assert confirm(client, enrolment, case.parents[0])["code"] == "family_held_back"


def test_a_confirmed_place_stays_and_an_unconfirmed_one_lapses(client, db, monkeypatch):
    case = Case(client, db)
    case.open()
    kept, lost = case.offered(0), case.offered(1)
    assert confirm(client, kept, case.parents[0])["state"] == "active"
    hold(db, kept["family_id"])
    hold(db, lost["family_id"])
    assert case.offered(0)["state"] == "active"

    real = clock.now
    monkeypatch.setattr(clock, "now", lambda: real() + timedelta(days=11))
    with db.transaction() as session:
        assert continuation.lapse(session) == 1
    parent = testing.headers("parent", family_id=lost["family_id"])
    found = client.get(f"/enrolments?term_id={case.next}", headers=parent).json()
    assert [e["state"] for e in found] == ["lapsed"]


def test_once_billing_says_paid_the_parent_confirms(client, db):
    case = Case(client, db)
    case.open()
    held = case.offered(0)
    hold(db, held["family_id"])
    assert confirm(client, held, case.parents[0])["code"] == "family_held_back"
    hold(db, held["family_id"], blocked=False)
    assert confirm(client, held, case.parents[0])["state"] == "active"


def test_paying_after_the_date_does_not_bring_a_released_place_back(client, db, monkeypatch):
    case = Case(client, db)
    case.open()
    held = case.offered(0)
    hold(db, held["family_id"])
    real = clock.now
    monkeypatch.setattr(clock, "now", lambda: real() + timedelta(days=11))
    with db.transaction() as session:
        continuation.lapse(session)
    hold(db, held["family_id"], blocked=False)
    office = testing.headers("office")  # signed on the new date
    assert confirm(client, held, office)["code"] == "cannot_change"


def applicant(client, db, school) -> tuple[dict, dict]:
    """A family already at the school applies again; returns the application and its parent."""
    _, family = school.student()
    email = client.get(f"/families/{family}", headers=OFFICE).json()["contacts"][0]["email"]
    apply(client, school, email)
    open_the_link(db)
    (found,) = listed(client)
    return found, testing.headers("parent", family_id=family)


def accept(client, application: dict, parent) -> dict:
    return client.post(f"/offers/{application['id']}/accept", headers=parent).json()


def test_no_offer_for_a_coming_term_and_the_place_in_the_queue_stays(client, db):
    school = School(client)
    found, _ = applicant(client, db, school)
    act(client, found["id"], "wait")
    hold(db, found["family_id"])

    answer = act(client, found["id"], "offer", individual_offer(school), expect=409)
    assert answer["code"] == "family_held_back"
    assert listed(client)[0]["state"] == "waiting"
    (queue,) = client.get("/waiting-lists", headers=OFFICE).json()
    assert [a["id"] for a in queue["applications"]] == [found["id"]]
    enrolled = client.get(f"/enrolments?term_id={school.term}", headers=OFFICE).json()
    assert enrolled == []
    assert testing.published(db, shared, "place_offered") == []

    hold(db, found["family_id"], blocked=False)
    assert act(client, found["id"], "offer", individual_offer(school))["state"] == "offered"


def test_a_trial_can_be_booked_and_a_refused_offer_keeps_it(client, db):
    school = School(client)
    found, _ = applicant(client, db, school)
    hold(db, found["family_id"])
    trial = {
        "teacher_id": school.teacher,
        "room_id": school.piano_room,
        "day": str(school.first),
        "start": "10:00",
    }
    booked = act(client, found["id"], "trial", trial)
    act(client, found["id"], "offer", individual_offer(school), expect=409)
    (after,) = listed(client)
    assert (after["state"], after["trial"]) == ("trial_booked", booked["trial"])


def test_an_offer_made_before_the_block_waits_for_the_money(client, db):
    school = School(client)
    found, parent = applicant(client, db, school)
    act(client, found["id"], "offer", individual_offer(school))
    hold(db, found["family_id"])

    assert accept(client, found, parent)["code"] == "family_held_back"
    assert listed(client)[0]["state"] == "offered"
    hold(db, found["family_id"], blocked=False)
    assert accept(client, found, parent)["state"] == "accepted"


def test_the_office_cannot_enrol_directly_into_a_coming_term(client, db):
    school = School(client)
    student, family = school.student()
    group = school.group()
    requests = [
        school.lesson_request(student),
        {"student_id": student, "group_id": group["id"]},
    ]
    hold(db, family)
    for body in requests:
        assert school.post("/enrolments", expect=409, **body)["code"] == "family_held_back"
    hold(db, family, blocked=False)
    for body in requests:
        school.post("/enrolments", **body)


def test_the_term_that_is_running_stays_open(client, db):
    school = School(client, first=monday(0))
    found, parent = applicant(client, db, school)
    student, family = school.student()
    hold(db, found["family_id"])
    hold(db, family)

    school.post("/enrolments", **school.lesson_request(student, "17:00"))
    act(client, found["id"], "offer", individual_offer(school))
    assert accept(client, found, parent)["state"] == "accepted"
