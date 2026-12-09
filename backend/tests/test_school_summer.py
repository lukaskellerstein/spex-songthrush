"""The summer course: five mornings in July, paid by card when booked."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from school_world import D, T, World, at
from st_common.errors import ApiError
from st_school import concerts, main, models, people, summer

FIRST = D(2027, 7, 12)  # Monday; bookings are counted at the end of Monday 5 July


def code(fn, *a, **kw):
    with pytest.raises(ApiError) as e:
        fn(*a, **kw)
    return e.value.code


class Camp(World):
    def __init__(self, s):
        super().__init__(s)
        at(D(2027, 5, 3))
        self.course = summer.create(s, FIRST, self.hall.id, 3500)

    def book(self, child="Ela", email=None, birth=D(2017, 3, 1), **kw):
        email = email or f"{child.lower()}@example.com"
        return summer.book(self.s, self.course.id, parent_name="Rodič " + child, email=email, phone="777",
                           language="cs", child_name=child, birth_date=birth, **kw)

    def paid(self, child="Ela", **kw):
        b = self.book(child, **kw)
        summer.paid(self.s, b.id)
        return b


@pytest.fixture
def c(school):
    return Camp(school)


def test_a_booking_asks_billing_for_the_money_and_is_booked_only_once_paid(c):
    b = c.book()
    assert b.status == "paying"
    (ask,) = c.events("summer.checkout")
    assert (ask["booking_id"], ask["amount"], ask["email"]) == (b.id, 3500, "ela@example.com")
    assert ask["expires"] == "2027-05-03T12:30:00"
    assert not c.events("summer.booked")
    summer.paid(c.s, b.id)
    summer.paid(c.s, b.id)  # a repeated event changes nothing
    assert b.status == "booked"
    (told,) = c.events("summer.booked")
    assert (told["student_name"], told["date"], told["last"], told["total"]) == ("Ela", "2027-07-12", "2027-07-16", 3500)


@pytest.mark.parametrize("birth, ok", [
    (D(2020, 7, 12), True),   # 7 on the first day
    (D(2020, 7, 13), False),  # still 6
    (D(2014, 7, 13), True),   # still 12
    (D(2014, 7, 12), False),  # 13 on the first day
])
def test_children_from_7_to_12_on_the_first_day(c, birth, ok):
    if ok:
        assert c.book(birth=birth).status == "paying"
    else:
        assert code(c.book, birth=birth) == "summer_age"


def test_at_most_12_children_and_a_place_is_held_only_for_a_while(c):
    for i in range(11):
        c.paid(f"Child{i}")
    c.book("Twelfth")  # paying
    assert code(c.book, "Thirteenth") == "summer_full"
    at(D(2027, 5, 3), 12, 45)  # the twelfth never paid
    assert c.book("Thirteenth").status == "paying"


def test_money_that_arrives_when_no_place_is_left_goes_back(c):
    slow = c.book("Slow")
    at(D(2027, 5, 3), 13)
    for i in range(12):
        c.paid(f"Child{i}")
    summer.paid(c.s, slow.id)
    assert slow.status == "returned"
    (back,) = c.events("summer.refund")
    assert (back["booking_id"], back["reason"]) == (slow.id, "full")


def test_money_for_a_booking_we_no_longer_have_goes_back(c):
    summer.paid(c.s, "gone")
    assert c.events("summer.refund") == [{"booking_id": "gone", "family_id": None}]


def test_trying_again_keeps_the_same_booking(c):
    first = c.book()
    assert c.book().id == first.id
    summer.paid(c.s, first.id)
    assert code(c.book) == "already_booked"
    assert summer.free_places(c.s, c.course) == 11


def test_one_address_cannot_hold_all_the_places(c):
    for i in range(4):
        c.book(f"Child{i}", email="one@example.com")
    assert code(c.book, "Fifth", email="one@example.com") == "too_many_unpaid"


def test_fewer_than_6_a_week_before_cancels_and_returns_the_money(c):
    booked = [c.paid(f"Child{i}") for i in range(5)]
    c.book("Unpaid")
    at(D(2027, 7, 5), 23, 59)
    summer.decide(c.s)
    assert c.course.status == "open"
    at(D(2027, 7, 6), 0, 20)
    summer.decide(c.s)
    summer.decide(c.s)
    assert c.course.status == "cancelled"
    back = c.events("summer.refund")
    assert sorted(x["booking_id"] for x in back) == sorted(b.id for b in booked)
    assert {x["reason"] for x in back} == {"cancelled"}
    assert code(c.book, "Late") == "summer_closed"


def test_6_children_and_the_course_goes_ahead_and_still_takes_bookings(c):
    for i in range(6):
        c.paid(f"Child{i}")
    at(D(2027, 7, 6), 1)
    summer.decide(c.s)
    assert c.course.status == "going" and not c.events("summer.refund")
    assert c.paid("Late").status == "booked"
    at(FIRST, 8)
    assert code(c.book, "TooLate") == "summer_closed"


def test_a_payment_that_arrives_after_the_cancellation_goes_back(c):
    at(D(2027, 7, 5), 23, 50)
    b = c.book()
    assert c.events("summer.checkout")[0]["expires"] == "2027-07-06T00:00:00"  # never past the counting day
    at(D(2027, 7, 6), 0, 20)
    summer.decide(c.s)
    summer.paid(c.s, b.id)
    assert b.status == "returned" and c.events("summer.refund")[0]["reason"] == "cancelled"


def test_no_booking_after_the_counting_day_while_the_check_has_not_run(c):
    at(D(2027, 7, 6), 0, 1)
    assert code(c.book) == "summer_closed"


def test_a_check_that_comes_late_never_cancels_a_course_that_has_started(c):
    c.paid()
    at(FIRST, 7)
    summer.decide(c.s)
    assert c.course.status == "open" and not c.events("summer.refund")


def test_the_course_needs_the_hall_a_price_and_more_than_a_week(c):
    later = D(2027, 8, 2)
    assert code(summer.create, c.s, later, c.piano.id, 3500) == "room_unsuitable"
    assert code(summer.create, c.s, later, c.hall.id, 0) == "invalid"
    assert code(summer.create, c.s, D(2027, 5, 10), c.hall.id, 3500) == "bad_dates"
    assert code(summer.create, c.s, FIRST + timedelta(4), c.hall.id, 3500) == "summer_then"


def test_the_hall_is_taken_on_all_five_mornings(c):
    for day in (FIRST, FIRST + timedelta(4)):
        assert code(concerts.create, c.s, "X", day, T(11), T(13), c.hall.id) == "summer_then"
    concerts.create(c.s, "Evening", FIRST, T(17), T(19), c.hall.id)
    concerts.create(c.s, "Saturday", FIRST + timedelta(5), T(10), T(11), c.hall.id)
    concerts.create(c.s, "Morning", D(2027, 8, 4), T(10), T(11), c.hall.id)
    assert code(summer.create, c.s, D(2027, 8, 2), c.hall.id, 3500) == "concert_booked"


def test_a_family_known_only_from_the_course_is_exported_and_erased_a_year_later(c):
    b = c.paid()
    family_id = c.s.get(models.Student, b.student_id).family_id
    assert people.export(c.s, family_id)["students"][0]["summer_courses"][0]["first_day"] == FIRST
    at(D(2028, 7, 15))
    people.erase_departed(c.s)
    assert c.s.get(models.Family, family_id)
    at(D(2028, 7, 17))
    people.erase_departed(c.s)
    assert not c.s.get(models.Family, family_id)
    assert not c.s.scalar(select(models.SummerBooking.id))


def test_anyone_books_and_only_the_director_sets_up_a_course(school_db):
    with school_db.session() as s:
        camp = Camp(s)
        course_id, hall = camp.course.id, camp.hall.id
    api = TestClient(main.create(school_db))
    (shown,) = api.get("/api/school/public/summer").json()
    assert (shown["first_day"], shown["last_day"], shown["price"], shown["free"], shown["open"]) == (
        "2027-07-12", "2027-07-16", 3500, 12, True)
    body = {"parent_name": "Jana", "email": "jana@example.com", "phone": "777 000", "language": "en",
            "child_name": "Ela", "birth_date": "2017-03-01"}
    booking = api.post(f"/api/school/public/summer/{course_id}/bookings", json=body).json()["booking_id"]
    office = {"x-user-id": "u", "x-role": "office"}
    director = {"x-user-id": "d", "x-role": "director"}
    new = {"first_day": "2027-08-02", "room_id": hall, "price": 3000}
    assert api.post("/api/school/summer", json=new, headers=office).status_code == 403
    assert api.post("/api/school/summer", json=new, headers=director).status_code == 200
    assert api.get("/api/school/summer").status_code == 401
    listed = api.get("/api/school/summer", headers=office).json()
    july = next(x for x in listed if x["id"] == course_id)
    (row,) = july["bookings"]
    assert (row["id"], row["student_name"], row["phone"], row["status"]) == (booking, "Ela", "777 000", "paying")
    with school_db.session() as s:
        family_id = s.scalar(select(models.Family.id).where(models.Family.email == "jana@example.com"))
    parent = {"x-user-id": "p", "x-role": "parent", "x-family-id": family_id}
    again = api.post(f"/api/school/me/summer/{course_id}/bookings",
                     json={"child_name": "Ela", "birth_date": "2017-03-01"}, headers=parent)
    assert again.json() == {"booking_id": booking}
