"""User story 3: a week before, the course goes ahead or the money goes back."""

from datetime import timedelta

import pytest

from app.events import summer as events
from app.jobs import summer as jobs
from common.web import ApiError
from tests.camp import SECOND, Camp, at
from tests.school import OFFICE

pytestmark = pytest.mark.integration


def nothing_more(course_id, instant):
    return []


@pytest.mark.parametrize("children, state", [(5, "cancelled"), (6, "going_ahead")])
def test_five_cancel_and_six_go_ahead(client, db, monkeypatch, children, state):
    camp = Camp(client, db)
    course = camp.course()
    bookings = [camp.book(course)[0] for _ in range(children)]
    at(monkeypatch, camp.decide_at() - SECOND)
    assert jobs.decide(db, nothing_more) == 0
    at(monkeypatch, camp.decide_at())
    assert jobs.decide(db, nothing_more) == 1
    assert jobs.decide(db, nothing_more) == 0
    assert camp.detail(course)["state"] == state
    refunds = camp.published("summer_refund_due")
    assert len(refunds) == (5 if state == "cancelled" else 0)
    assert {camp.state(b) for b in bookings} == {"cancelled" if state == "cancelled" else "booked"}


@pytest.mark.parametrize("late, state", [(timedelta(), "going_ahead"), (SECOND, "cancelled")])
def test_a_payment_still_on_the_way_counts_if_made_in_time(client, db, monkeypatch, late, state):
    camp = Camp(client, db)
    course = camp.course()
    for _ in range(5):
        camp.book(course)
    _, headers, student = camp.family()
    at(monkeypatch, camp.decide_at() - timedelta(minutes=10))
    booking = camp.hold(course, headers, student)
    data = camp.payment(booking, paid_at=camp.decide_at() + late)
    # Run days late: the answer is the same.
    at(monkeypatch, camp.decide_at() + timedelta(days=2))
    jobs.decide(db, lambda course_id, instant: [data])
    assert camp.detail(course)["state"] == state
    camp.deliver(events.paid, "summer_paid", data)
    assert camp.state(booking) == ("booked" if state == "going_ahead" else "cancelled")


def test_a_given_up_place_does_not_count(client, db, monkeypatch):
    camp = Camp(client, db)
    course = camp.course()
    booking, headers, _ = camp.book(course)
    for _ in range(5):
        camp.book(course)
    assert client.post(f"/summer/bookings/{booking}/give-up", headers=headers).is_success
    at(monkeypatch, camp.decide_at())
    jobs.decide(db, nothing_more)
    assert camp.detail(course)["state"] == "cancelled"


def test_nothing_is_decided_without_billing(client, db, monkeypatch):
    camp = Camp(client, db)
    course = camp.course()
    at(monkeypatch, camp.decide_at())

    def silent(course_id, instant):
        raise ApiError(503, "service_unavailable")

    assert jobs.decide(db, silent) == 0
    found = camp.detail(course)
    assert (found["state"], found["decision_pending"]) == ("published", True)


def test_one_email_names_both_children_and_the_hall_is_free(client, db):
    camp = Camp(client, db)
    course = camp.course()
    family, headers, first = camp.family()
    second = camp.school.post("/students", family_id=family, name="Druhé", birth_date="2018-01-01")[
        "id"
    ]
    for student in (first, second):
        camp.pay(camp.hold(course, headers, student))
    wrong = client.post(
        f"/summer/courses/{course}/cancel", json={"confirm_bookings": 1}, headers=OFFICE
    )
    assert wrong.json()["code"] == "changed"
    camp.school.post(f"/summer/courses/{course}/cancel", confirm_bookings=2)
    (told,) = camp.published("summer_course_cancelled")
    (only,) = told["families"]
    assert {c["name"] for c in only["children"]} == {"Dítě", "Druhé"}
    assert [c["amount"] for c in only["children"]] == [3000, 3000]
    assert camp.hold(course, headers, first, 409) == "booking_closed"
    camp.course()  # the hall and the teacher are free again


def test_a_payment_after_the_cancellation_goes_straight_back(client, db):
    camp = Camp(client, db)
    course = camp.course()
    _, headers, student = camp.family()
    booking = camp.hold(course, headers, student)
    camp.school.post(f"/summer/courses/{course}/cancel", confirm_bookings=0)
    camp.pay(booking)
    assert camp.state(booking) == "refused"
    assert camp.published("summer_refund_due")[0]["reason"] == "course_cancelled"
    assert camp.published("summer_booking_refused")


def test_no_cancelling_once_started_and_no_cancelling_by_itself_later(client, db, monkeypatch):
    camp = Camp(client, db)
    course = camp.course()
    bookings = [camp.book(course) for _ in range(6)]
    at(monkeypatch, camp.decide_at())
    jobs.decide(db, nothing_more)
    assert (
        client.post(
            f"/summer/bookings/{bookings[0][0]}/give-up", headers=bookings[0][1]
        ).status_code
        == 409
    )
    jobs.decide(db, nothing_more)
    assert camp.detail(course)["state"] == "going_ahead"
    at(monkeypatch, camp.decide_at() + timedelta(days=7))
    answer = client.post(
        f"/summer/courses/{course}/cancel", json={"confirm_bookings": 6}, headers=OFFICE
    )
    assert answer.json()["code"] == "already_started"
