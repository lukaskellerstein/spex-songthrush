from concurrent.futures import ThreadPoolExecutor

import pytest
from summer_setup import MONDAY, Summer


@pytest.fixture
def summer(world):
    return Summer(world).open()


def test_019_a1_the_office_sets_up_a_july_week_in_the_hall(world):
    school = Summer(world).open(price=None)
    [course] = school.office.get("/summer/courses")
    assert (course["start"], course["end"]) == (MONDAY, "2027-07-16")
    assert (course["from"], course["to"], course["places"]) == ("09:00", "12:00", 12)
    assert (course["min_age"], course["max_age"], course["room"]) == (7, 12, "hall")
    for start, reason in [("2027-07-13", "not_a_july_monday"), ("2027-08-02", "not_a_july_monday")]:
        assert school.office.post("/summer/courses", {"start": start}, expect=422) == {
            "detail": reason}
    world.at("2027-07-19T08:00")
    assert school.office.post("/summer/courses", {"start": "2027-07-26"}, expect=422) == {
        "detail": "too_soon"}


def test_019_a2_only_the_director_sets_the_price(world):
    school = Summer(world).open(price=None)
    assert school.public() == []
    assert school.hold("Anna", expect=422) == {"detail": "course_closed"}
    school.office.put(f"/summer/courses/{school.course}/price", {"price": 3000}, expect=403)
    school.director.put(f"/summer/courses/{school.course}/price", {"price": 0}, expect=422)
    school.director.put(f"/summer/courses/{school.course}/price", {"price": 2999.5}, expect=422)
    school.director.put(f"/summer/courses/{school.course}/price", {"price": 3000})
    assert school.public()[0]["price"] == 3000


def test_019_a3_nothing_else_books_the_hall_then(summer):
    concert = {"title": "July", "date": "2027-07-14", "start": "11:00", "minutes": 60,
               "room_id": summer.rooms["hall"], "program": []}
    assert summer.office.post("/concerts", concert, expect=422) == {
        "detail": "summer_course_then"}
    summer.office.post("/concerts", {**concert, "start": "17:00"})
    assert summer.office.post("/summer/courses", {"start": MONDAY}, expect=422) == {
        "detail": "summer_course_then"}
    # A single lesson is asked about in the same way.
    from school import timetable

    with summer.world.apps["school"].state.sessions() as session:
        with pytest.raises(Exception, match="summer_course_then"):
            timetable.check_clashes(
                session, [__import__("datetime").date(2027, 7, 12)], 600, 30, None,
                summer.rooms["hall"])


def test_019_a4_a_visitor_books_without_signing_in(summer):
    assert summer.hold("Anna", privacy=False, expect=422) == {
        "detail": "privacy_not_acknowledged"}
    for missing in ("parent_name", "email", "phone", "first_name", "last_name", "birth_date"):
        form = summer.form("Anna")
        del form[missing]
        summer.visitor.post(f"/public/summer/{summer.course}/book", form, expect=422)
    assert summer.hold("Anna", language="en")["amount"] == 3000


def test_019_a5_wrong_age_twice_or_too_late_is_refused(summer):
    # The course starts on 12 July 2027.
    for born in ("2020-07-13", "2014-07-12"):
        assert summer.hold("Young", birth_date=born, expect=422) == {"detail": "wrong_age"}
    summer.hold("Seven", birth_date="2020-07-12")
    summer.hold("Twelve", birth_date="2014-07-13")
    summer.book("Anna")
    again = summer.hold("Anna", email="other@example.test", expect=422)
    assert again == {"detail": "already_booked"}
    summer.world.at("2027-07-11T23:00")
    summer.hold("Late")
    summer.world.at("2027-07-12T00:01")
    assert summer.hold("Later", expect=422) == {"detail": "course_closed"}


def test_019_a6_never_more_than_twelve(summer):
    def send(number: int) -> int:
        client = summer.world.client("school", None)
        response = client.http.post(
            f"/public/summer/{summer.course}/book", json=summer.form(f"Kid{number}"))
        return response.status_code

    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(send, range(20)))
    assert codes.count(201) == 12 and codes.count(422) == 8
    assert summer.public()[0]["places_left"] == 0
    # A place that is left is free again after 15 minutes; a failed payment frees it at once.
    summer.world.at("2027-05-03T10:16")
    assert summer.public()[0]["places_left"] == 12
    held = summer.hold("Failing")["booking_id"]
    assert summer.public()[0]["places_left"] == 11
    assert summer.pay(held, "declined") == {"status": "failed"}
    assert summer.public()[0]["places_left"] == 12


def test_019_a7_only_a_successful_payment_counts_and_makes_no_invoice(summer):
    declined = summer.hold("Anna")["booking_id"]
    summer.pay(declined, "declined")
    assert summer.bookings() == []
    booking = summer.book("Anna")
    [item] = summer.bookings()
    assert (item["id"], item["status"], item["amount"]) == (booking, "paid", 3000)
    billing = summer.world.client("billing", "office")
    assert billing.get("/invoices") == []
    summer.till.post(f"/public/summer/{booking}/finish", {"answer": "success"}, expect=422)
    late = summer.hold("Ben")["booking_id"]
    summer.world.flush()
    summer.world.at("2027-05-03T10:16")
    assert summer.till.post(f"/public/summer/{late}/card", expect=422) == {
        "detail": "hold_expired"}
    # The data of an unpaid booking is gone after a day.
    summer.world.at("2027-05-05T10:00")
    summer.world.jobs()
    for service, table in [("school", "summer_bookings"), ("billing", "summer_payments")]:
        with summer.world.apps[service].state.sessions() as session:
            from sqlalchemy import text

            assert session.execute(text(f"SELECT count(*) FROM {table}")).scalar() == 1


def test_019_a8_one_email_in_the_familys_language(summer):
    summer.book("Anna", language="en")
    [mail] = summer.world.mail("anna@example.test")
    for part in ("Anna Summer", "12 July 2027", "16 July 2027", "9:00", "12:00", "3000 CZK"):
        assert part in mail
    summer.book("Ben")
    [mail] = summer.world.mail("ben@example.test")
    assert "12. 7. 2027" in mail and "3000 Kč" in mail
    choices = summer.parent("ben@example.test", "messages").get("/my/choices")
    assert not any("summer" in str(c) for c in choices)


def test_019_a9_the_parent_sees_it_and_a_known_email_is_one_family(summer):
    summer.book("Anna")
    summer.book("Ben", email="anna@example.test")
    [family] = summer.office.get("/families")
    assert sorted(s["first_name"] for s in family["students"]) == ["Anna", "Ben"]
    mine = summer.parent("anna@example.test").get("/my/summer")
    assert sorted(b["child"] for b in mine) == ["Anna Summer", "Ben Summer"]
    summer.world.client("identity", None).post(
        "/parent/link", {"email": "anna@example.test"})
    summer.world.flush()
    assert any("/parent/enter#" in m for m in summer.world.mail("anna@example.test"))
    # A family that only came for the summer is not "the whole school".
    summer.office.post("/broadcast", {"scope": "all", "subject": "s", "body": "b"}, expect=422)


def test_019_a10_the_office_sees_bookings_and_downloads_payments(summer):
    summer.book("=Anna")
    [item] = summer.bookings()
    assert (item["child"], item["age"], item["status"]) == ("=Anna Summer", 9, "paid")
    assert (item["parent_name"], item["phone"]) == ("Parent of =Anna", "+420600000000")
    billing = summer.world.client("billing", "office")
    lines = billing.get("/summer/payments.csv").text.lstrip("﻿").splitlines()
    assert lines == [
        "date;type;amount;parent;child;course_start",
        "2027-05-03;payment;3000;Parent of =Anna;'=Anna Summer;2027-07-12",
    ]
    for role in ("teacher", "parent"):
        summer.world.client("billing", role).get("/summer/payments.csv", expect=403)
        summer.world.client("school", role).get(
            f"/summer/courses/{summer.course}/bookings", expect=403)


def test_019_a11_download_and_deletion(summer):
    summer.book("Anna")
    parent = "anna@example.test"
    assert summer.parent(parent).get("/my/data")["summer_bookings"][0]["first_name"] == "Anna"
    assert summer.parent(parent, "billing").get("/my/data")["summer_payments"][0]["amount"] == 3000
    summer.world.at("2028-07-15T09:00")
    summer.world.jobs()
    assert len(summer.office.get("/families")) == 1
    summer.world.at("2028-07-16T09:00")
    summer.world.jobs()
    assert summer.office.get("/families") == [] and summer.bookings() == []
    assert summer.world.mail(parent) == []
    billing = summer.world.client("billing", "office")
    assert "Anna Summer" in billing.get("/summer/payments.csv").text
    summer.world.at("2038-01-02T09:00")
    summer.world.jobs()
    assert "Anna" not in billing.get("/summer/payments.csv").text
