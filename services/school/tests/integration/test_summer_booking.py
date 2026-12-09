"""User story 2: holding, paying, giving up."""

import threading
import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import delete, select

from app.db.models import Contact, Family, Student, SummerBooking
from app.events import summer as events
from common import clock
from tests.camp import SECOND, TEN, Camp, at
from tests.school import OFFICE

pytestmark = pytest.mark.integration


def test_ages_seven_to_twelve_on_the_first_morning(client, db):
    camp = Camp(client, db)
    course = camp.course()
    first = camp.first
    seven = first.replace(year=first.year - 7)
    thirteen = first.replace(year=first.year - 13)
    for born, expect in (
        (seven + timedelta(days=1), 409),
        (seven, 201),
        (thirteen + timedelta(days=1), 201),
        (thirteen, 409),
    ):
        _, headers, student = camp.family(born)
        found = camp.hold(course, headers, student, expect)
        assert expect == 201 or found == "age_outside_range"


def test_a_new_child_is_added_with_no_photos_unless_said(client, db):
    camp = Camp(client, db)
    course = camp.course()
    family, headers, _ = camp.family()
    body = {"child_name": "Nové", "birth_date": str(TEN)}
    assert client.post(f"/summer/courses/{course}/bookings", json=body, headers=headers).is_success
    with db.transaction() as session:
        child = session.scalar(select(Student).where(Student.name == "Nové"))
        assert str(child.family_id) == family and child.photo_consent is False
    young = {"child_name": "Malé", "birth_date": str(clock.today() - timedelta(days=900))}
    refused = client.post(f"/summer/courses/{course}/bookings", json=young, headers=headers)
    assert refused.json()["code"] == "age_outside_range"
    with db.transaction() as session:
        assert session.scalar(select(Student).where(Student.name == "Malé")) is None


def test_another_familys_child_and_booking_do_not_exist(client, db):
    camp = Camp(client, db)
    course = camp.course()
    booking, _, _ = camp.book(course)
    _, other, _ = camp.family()
    _, _, student = camp.family()
    camp.hold(course, other, student, 404)
    answer = client.post(f"/summer/bookings/{booking}/give-up", headers=other)
    assert answer.status_code == 404
    assert client.get("/my/summer", headers=other).json()["bookings"] == []


def test_the_thirteenth_child_finds_it_full(client, db):
    camp = Camp(client, db)
    course = camp.course()
    for _ in range(12):
        camp.book(course)
    _, headers, student = camp.family()
    assert camp.hold(course, headers, student, 409) == "course_full"


def test_two_parents_cannot_both_hold_the_last_place(client, db):
    camp = Camp(client, db)
    for round_ in range(4):
        course = camp.course(first_day=str(camp.first + timedelta(weeks=round_)), max_children=6)
        for _ in range(5):
            camp.book(course)
        parents = [camp.family(), camp.family()]
        barrier, answers = threading.Barrier(2), []

        def book(parent, course=course, barrier=barrier, answers=answers):
            _, headers, student = parent
            barrier.wait()
            answers.append(
                client.post(
                    f"/summer/courses/{course}/bookings",
                    json={"student_id": student},
                    headers=headers,
                )
            )

        threads = [threading.Thread(target=book, args=(p,)) for p in parents]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert sorted(a.status_code for a in answers) == [201, 409]


def test_a_hold_lasts_fifteen_minutes(client, db, monkeypatch):
    camp = Camp(client, db)
    course = camp.course(min_children=1, max_children=1)
    _, first, child = camp.family()
    start = clock.now()
    at(monkeypatch, start)
    held = camp.hold(course, first, child)
    # The same parent pressing again keeps the same place.
    assert camp.hold(course, first, child) == held
    _, second, other = camp.family()
    at(monkeypatch, start + timedelta(minutes=15) - SECOND)
    assert camp.hold(course, second, other, 409) == "course_full"
    at(monkeypatch, start + timedelta(minutes=15))
    camp.hold(course, second, other)


def test_payment_books_once_and_says_so_once(client, db):
    camp = Camp(client, db)
    course = camp.course()
    _, headers, student = camp.family()
    booking = camp.hold(course, headers, student)
    data = camp.pay(booking)
    camp.deliver(events.paid, "summer_paid", data)
    assert camp.state(booking) == "booked"
    (told,) = camp.published("summer_booked")
    assert (told["amount"], told["start"], told["end"], told["room"]) == (
        3000,
        "09:00",
        "12:00",
        "Sál",
    )
    assert camp.hold(course, headers, student, 409) == "already_booked"


def test_a_failed_payment_frees_the_place(client, db):
    camp = Camp(client, db)
    course = camp.course(min_children=1, max_children=1)
    _, headers, student = camp.family()
    booking = camp.hold(course, headers, student)
    camp.deliver(events.payment_failed, "summer_payment_failed", {"booking_id": booking})
    assert camp.state(booking) == "lapsed"
    assert camp.published("summer_booked") == []
    _, other, child = camp.family()
    camp.hold(course, other, child)


def test_a_late_payment_books_if_there_is_room(client, db, monkeypatch):
    camp = Camp(client, db)
    course = camp.course()
    _, headers, student = camp.family()
    booking = camp.hold(course, headers, student)
    at(monkeypatch, clock.now() + timedelta(minutes=20))
    camp.pay(booking)
    assert camp.state(booking) == "booked"


def test_a_late_payment_for_a_full_course_goes_back(client, db, monkeypatch):
    camp = Camp(client, db)
    course = camp.course(min_children=1, max_children=1)
    _, headers, student = camp.family()
    booking = camp.hold(course, headers, student)
    at(monkeypatch, clock.now() + timedelta(minutes=20))
    camp.book(course)
    camp.pay(booking)
    assert camp.state(booking) == "refused"
    (due,) = camp.published("summer_refund_due")
    assert due["reason"] == "no_place"
    assert camp.published("summer_booking_refused")[0]["reason"] == "no_place"


def test_paying_twice_gets_the_second_payment_back(client, db):
    camp = Camp(client, db)
    course = camp.course()
    booking, _, _ = camp.book(course)
    second = camp.pay(booking)
    assert camp.state(booking) == "booked"
    assert camp.published("summer_refund_due")[0]["payment_id"] == second["payment_id"]


def test_a_place_is_given_up_until_the_decision_time(client, db, monkeypatch):
    camp = Camp(client, db)
    course = camp.course()
    booking, headers, _ = camp.book(course)
    later, other, _ = camp.book(course)
    at(monkeypatch, camp.decide_at() - SECOND)
    assert client.post(f"/summer/bookings/{booking}/give-up", headers=headers).is_success
    assert camp.published("summer_refund_due")[0]["reason"] == "given_up"
    assert camp.detail(course)["booked"] == 1
    at(monkeypatch, camp.decide_at())
    answer = client.post(f"/summer/bookings/{later}/give-up", headers=other)
    assert answer.json()["code"] == "too_late"
    (mine,) = client.get("/my/summer", headers=other).json()["bookings"]
    assert mine["can_give_up"] is False


def test_billing_is_told_only_about_a_live_hold_of_that_family(client, db, monkeypatch):
    camp = Camp(client, db)
    course = camp.course()
    family, headers, student = camp.family()
    booking = camp.hold(course, headers, student)
    ask = events.hold_replier(db)
    answer = ask({"booking_id": booking, "family_id": family})
    assert answer["amount"] == 3000 and answer["snapshot"]["birth_date"] == str(TEN)
    with pytest.raises(Exception, match="not_found"):
        ask({"booking_id": booking, "family_id": str(uuid.uuid4())})
    at(monkeypatch, clock.now() + timedelta(minutes=15))
    with pytest.raises(Exception, match="hold_lapsed"):
        ask({"booking_id": booking, "family_id": family})


def test_a_sign_up_makes_a_family_only_once_the_address_is_proven(client, db):
    camp = Camp(client, db)
    course = camp.course()
    body = {"course_id": course, "contact_name": "Nová", "email": "nova@example.test"}
    for _ in range(2):
        assert client.post("/public/summer/sign-up", json=body).status_code == 403
        sent = client.post("/public/summer/sign-up", json=body, headers={"X-Requested-With": "t"})
        assert (sent.status_code, sent.json()) == (202, {"accepted": True})
    with db.transaction() as session:
        assert session.scalar(select(Contact).where(Contact.email == body["email"])) is None
    first, second = camp.published("summer_signup_submitted")
    ask = events.signup_replier(db)
    answer = ask({"signup_id": first["signup_id"]})
    assert ask({"signup_id": first["signup_id"]}) == answer
    # A second link of the same address joins the same family.
    assert ask({"signup_id": second["signup_id"]})["family_id"] == answer["family_id"]
    with db.transaction() as session:
        assert session.get(Family, uuid.UUID(answer["family_id"])).came_for_summer


def test_after_a_restore_a_paid_place_comes_back_with_its_family(client, db):
    camp = Camp(client, db)
    course = camp.course()
    family, headers, student = camp.family()
    booking = camp.hold(course, headers, student)
    snapshot = events.hold_replier(db)({"booking_id": booking, "family_id": family})["snapshot"]
    data = camp.payment(booking) | {"snapshot": snapshot}
    with db.transaction() as session:  # the backup had none of them
        session.execute(delete(SummerBooking))
        session.execute(delete(Student).where(Student.id == uuid.UUID(student)))
        session.execute(delete(Contact).where(Contact.family_id == uuid.UUID(family)))
        session.execute(delete(Family).where(Family.id == uuid.UUID(family)))
    for _ in range(2):
        camp.deliver(events.paid, "summer_paid", data)
    assert camp.state(booking) == "booked"
    (row,) = camp.detail(course)["bookings"]
    assert row["contacts"][0]["email"] == snapshot["email"]


def test_after_a_restore_an_unknown_course_is_left_to_the_office(client, db):
    camp = Camp(client, db)
    data = {
        "booking_id": str(uuid.uuid4()),
        "payment_id": str(uuid.uuid4()),
        "course_id": str(uuid.uuid4()),
        "family_id": str(uuid.uuid4()),
        "amount": 3000,
        "paid_at": clock.now().isoformat(),
        "snapshot": {"birth_date": str(date(2017, 1, 1)), "student_id": str(uuid.uuid4())},
    }
    camp.deliver(events.paid, "summer_paid", data)
    assert camp.published("summer_refund_due") == [] and camp.published("summer_booked") == []


def test_after_a_restore_a_later_cancellation_is_not_undone(client, db):
    camp = Camp(client, db)
    course = camp.course()
    booking, _, _ = camp.book(course)
    told = camp.published("summer_booked")[0]
    refund = {"booking_id": booking, "payment_id": told["payment_id"], "course_id": course}
    camp.deliver(events.refunded, "summer_refunded", refund | {"reason": "course_cancelled"})
    found = client.get(f"/summer/courses/{course}", headers=OFFICE).json()
    assert (found["state"], found["booked"]) == ("cancelled", 0)
    # No further effect when told again.
    camp.deliver(events.refunded, "summer_refunded", refund | {"reason": "course_cancelled"})
    assert len(camp.published("summer_course_cancelled")) == 1
