"""Make-up entitlements, times, bookings and the money back."""

from app.handlers import SUBSCRIPTIONS
from songthrush_common import testing

from .conftest import TUESDAY, at, created, refused
from .test_lessons import job
from .test_placing import outcomes, together


def entitled(town, who) -> list[tuple[str, str]]:
    return [(e["date"], e["reason"]) for e in town.family_lessons(who["family"])["entitlements"]]


def undo(town, who, booking):
    return town.as_parent(who["family"], "POST", f"/family/makeups/{booking['id']}/cancel")


def excused(town, who, count=2) -> list[dict]:
    """The first lessons of the family, excused in time."""
    rows = town.family_lessons(who["family"])["lessons"][:count]
    for row in rows:
        assert created(town.excuse(who, row), 200)["mark"] == "excused"
    return rows


def test_one_excused_make_up_per_course_and_term(town):
    who = town.enrol()
    first, second = excused(town, who)
    offered, other = town.makeup_time("2026-09-15"), town.makeup_time("2026-09-22")
    shown = town.family_lessons(who["family"])["entitlements"]
    assert [(e["date"], e["reason"], e["term_end"]) for e in shown] == [
        ("2026-09-07", "excused", "2027-01-31")
    ]
    assert [t["makeup_time_id"] for t in shown[0]["times"]] == [offered["id"], other["id"]]

    booked = created(town.book(who, second["id"], offered))
    assert (booked["origin"], booked["date"], booked["start"], booked["teacher_name"]) == (
        "makeup", "2026-09-15", "17:00", "Petr Dvořák",
    )
    assert town.events("school.makeup_booked") == [
        {
            "family_id": who["family"],
            "student_name": "Dítě 1",
            "teacher_name": "Petr Dvořák",
            "starts_at": "2026-09-15T17:00:00+02:00",
            "room": "Malá",
            "building": "Hlavní budova",
        }
    ]
    assert entitled(town, who) == []
    refused(town.book(who, first["id"], other), 409, "no_entitlement")
    refused(town.book(who, second["id"], other), 409, "no_entitlement")
    # The teacher sees it and marks it like any other.
    seen = town.lesson("2026-09-15", role="teacher", user_id=town.petr)
    assert seen["origin"] == "makeup"
    at("2026-09-15", "18:00")
    created(town.mark(seen, role="teacher", user_id=town.petr), 200)
    assert entitled(town, who) == []  # used up


def test_cancelled_lessons_are_always_made_up_each(town):
    who = town.enrol()
    first, second, third, fourth = town.lessons()[:4]
    created(town.cancel(first), 200)
    created(town.cancel(second, "school"), 200)
    excused_one = town.family_lessons(who["family"])["lessons"][2]
    created(town.excuse(who, excused_one), 200)
    assert entitled(town, who) == [
        ("2026-09-07", "cancelled"), ("2026-09-14", "cancelled"), ("2026-09-21", "excused"),
    ]
    for missed, day in ((first, "2026-09-08"), (second, "2026-09-15"), (third, "2026-09-22")):
        created(town.book(who, missed["id"], town.makeup_time(day)))
    assert entitled(town, who) == []
    refused(town.book(who, fourth["id"], town.makeup_time("2026-09-29")), 409, "no_entitlement")


def test_not_excused_and_group_lessons_give_nothing(town):
    who = town.enrol()
    group = town.group(weekday=TUESDAY)
    member = town.member(2, group)
    lesson = town.lessons()[0]
    at("2026-09-06", "16:00")
    assert created(town.excuse(who, lesson), 200)["mark"] == "not_excused"
    group_lesson = town.family_lessons(member["family"])["lessons"][0]
    created(town.excuse(member, group_lesson), 200)
    created(town.cancel({"id": town.family_lessons(member["family"])["lessons"][1]["id"]},
                        "school"), 200)
    offered = town.makeup_time("2026-09-15")
    for family, missed in ((who, lesson), (member, group_lesson)):
        assert entitled(town, family) == []
        refused(town.book(family, missed["id"], offered), 409, "no_entitlement")


def test_what_booking_refuses(town):
    who, stranger = town.enrol(1), town.enrol(2, start="16:00")
    first = town.lessons()[0]
    created(town.cancel(first), 200)
    refused(town.book(stranger, first["id"], town.makeup_time("2026-09-09")), 404,
            "lesson_not_found")
    refused(town.book(who, first["id"], town.makeup_time("2026-09-09", teacher_id=town.jana,
                                                         start="18:00")),
            404, "makeup_time_not_found")
    refused(town.book(who, first["id"], town.makeup_time("2026-09-09", minutes=30,
                                                         start="19:00")),
            404, "makeup_time_not_found")
    refused(town.book(who, first["id"], town.makeup_time("2027-02-02")), 422,
            "makeup_after_term")
    soon = town.makeup_time("2026-09-07")
    at("2026-09-06", "17:01")
    refused(town.book(who, first["id"], soon), 409, "too_late")
    at("2026-09-06", "17:00")  # exactly 24 hours
    created(town.book(who, first["id"], soon))


def test_the_student_and_the_room_must_do(town):
    # One child: violin with Petr, and piano with Jana on Tuesdays.
    who = town.enrol()
    student = {"student_id": who["student"], "instrument": "piano"}
    piano = created(town.post(f"/families/{who['family']}/applications", student))
    created(town.offer(piano, course_id=town.course("piano"), teacher_id=town.jana,
                       room_id=town.piano_room, weekday=TUESDAY, start="17:00",
                       start_date="2026-09-08"))
    created(town.answer(piano, "accept"), 200)
    violin_lesson = town.lesson("2026-09-07")
    piano_lesson = town.lesson("2026-09-08")
    created(town.cancel(violin_lesson), 200)
    created(town.cancel(piano_lesson, "school"), 200)
    refused(town.book(who, violin_lesson["id"], town.makeup_time("2026-09-15")), 409,
            "student_busy")
    plain = town.makeup_time("2026-09-09", teacher_id=town.jana)
    refused(town.book(who, piano_lesson["id"], plain), 422, "room_not_suitable")


def test_a_blocked_family_cannot_book(town):
    who = town.enrol()
    first = town.lessons()[0]
    created(town.cancel(first), 200)
    offered = town.makeup_time("2026-09-15")

    def block(blocked, version):
        data = {"family_id": who["family"], "blocked": blocked, "version": version}
        message = testing.envelope("billing.family_block_changed", data)
        testing.deliver(town.db, SUBSCRIPTIONS, message)

    block(True, 1)
    refused(town.book(who, first["id"], offered), 409, "family_blocked")
    block(False, 2)
    created(town.book(who, first["id"], offered))


def test_two_at_once_get_one_time(town):
    one, two = town.enrol(1), town.enrol(2, start="16:00")
    first, second = town.lessons(to="2026-09-07")
    created(town.cancel(first), 200)
    created(town.cancel(second), 200)
    offered = town.makeup_time("2026-09-15")
    results = together(
        lambda: town.book(one, first["id"], offered),
        lambda: town.book(two, second["id"], offered),
    )
    assert outcomes(results) == [(201, ""), (409, "makeup_time_taken")]


def test_offering_a_time_is_checked(town):
    town.enrol()

    def offer(day="2026-09-15", **changes):
        body = {"date": day, "start": "17:00", "minutes": 45, "room_id": town.plain_room,
                **changes}
        return town.post("/makeup-times", body, role="teacher", user_id=town.petr)

    refused(offer("2026-08-19"), 422, "date_in_past")
    refused(offer("2026-09-28"), 422, "not_teaching_day")
    refused(offer("2026-10-29"), 422, "not_teaching_day")
    refused(offer(start="12:00"), 422, "outside_hours")
    refused(offer("2026-09-14", start="15:00"), 409, "teacher_busy")
    refused(offer(teacher_id=town.jana), 403, "forbidden")
    refused(town.post("/makeup-times", {"date": "2026-09-15", "start": "17:00", "minutes": 45,
                                        "room_id": town.plain_room}), 422, "invalid_request")
    first = created(offer())
    refused(offer(start="17:30"), 409, "teacher_busy")
    refused(town.trial(town.applicant(3), date="2026-09-15", start="17:00"), 409, "teacher_busy")
    path = f"/makeup-times/{first['id']}"
    refused(town.delete(path, role="teacher", user_id=town.jana), 404, "makeup_time_not_found")
    assert town.delete(path, role="teacher", user_id=town.petr).status_code == 204
    created(offer(start="17:30"))


def test_the_parent_gives_a_booking_up(town):
    who = town.enrol()
    first = town.lessons()[0]
    created(town.cancel(first), 200)
    events = len(town.events("school.lesson_cancelled"))
    offered = town.makeup_time("2026-09-15")
    booking = created(town.book(who, first["id"], offered))
    refused(town.delete(f"/makeup-times/{offered['id']}"), 409, "makeup_time_taken")
    refused(undo(town, town.enrol(2, start="16:00"), booking), 404, "lesson_not_found")
    refused(undo(town, who, first), 404, "lesson_not_found")
    at("2026-09-14", "17:01")
    refused(undo(town, who, booking), 409, "too_late")
    at("2026-09-14", "17:00")
    assert created(undo(town, who, booking), 200)["cancelled_by"] == "parent"
    refused(undo(town, who, booking), 409, "lesson_cancelled")
    assert entitled(town, who) == [("2026-09-07", "cancelled")]
    assert created(town.get("/makeup-times"), 200)[0]["status"] == "open"
    assert len(town.events("school.lesson_cancelled")) == events


def test_a_booking_the_teacher_cancels_returns_the_entitlement(town):
    who = town.enrol()
    first = town.lessons()[0]
    created(town.excuse(who, first), 200)
    booking = created(town.book(who, first["id"], town.makeup_time("2026-09-15")))
    refused(town.excuse(who, booking), 409, "lesson_is_makeup")
    created(town.cancel(booking, "school"), 200)
    assert town.events("school.lesson_cancelled")[-1]["starts_at"].startswith("2026-09-15")
    assert entitled(town, who) == [("2026-09-07", "excused")]
    assert created(town.get("/makeup-times"), 200) == []  # withdrawn, not open again
    # A late excuse of a booking uses it up.
    late = created(town.book(who, first["id"], town.makeup_time("2026-09-22")))
    at("2026-09-22", "08:00")
    assert created(town.excuse(who, late), 200)["mark"] == "not_excused"
    assert entitled(town, who) == []


def test_a_re_mark_takes_back_the_booking_it_gave(town):
    who = town.enrol()
    first = town.lessons()[0]
    created(town.excuse(who, first), 200)
    booking = created(town.book(who, first["id"], town.makeup_time("2026-09-15")))
    at("2026-09-07", "16:00")
    created(town.mark(first, "attended"), 200)  # the child came after all (A11)
    rows = {r["id"]: r for r in town.lessons()}
    assert (rows[booking["id"]]["status"], rows[booking["id"]]["cancelled_by"]) == (
        "cancelled", "school",
    )
    assert town.events("school.lesson_cancelled")[-1]["lesson_id"] == booking["id"]
    assert entitled(town, who) == []


# --- money back --------------------------------------------------------------------------


def missed(town) -> dict:
    """A term with every kind of missed lesson; returns the lessons by what they are."""
    who = town.enrol()
    town.member(2, town.group(weekday=TUESDAY))
    mine = town.lessons(teacher_id=town.petr)[:5]
    never, taken, unmarked, excuse, group = (
        *mine[:4], town.lessons(teacher_id=town.jana)[0],
    )
    for lesson in (never, taken, unmarked, group):
        created(town.cancel(lesson), 200)
    created(town.excuse(who, excuse), 200)
    first = created(town.book(who, taken["id"], town.makeup_time("2026-10-06")))
    second = created(town.book(who, unmarked["id"], town.makeup_time("2026-10-13")))
    at("2026-10-07")
    created(town.mark(town.lesson(first["date"], teacher_id=town.petr), "not_excused"), 200)
    return {"never": never, "unmarked": unmarked, "booking": second, "who": who}


def refunds(town) -> list[dict]:
    job(town, "refunds-due")
    return town.events("school.refund_due")


def test_money_back_after_the_term_once(town):
    town.prices()
    lessons = missed(town)
    at("2027-01-31", "23:00")
    assert refunds(town) == []  # the term is not over
    at("2027-02-01")
    due = refunds(town)
    assert due == [
        {
            "refund_id": due[0]["refund_id"],
            "lesson_id": lessons["never"]["id"],
            "enrolment_id": lessons["who"]["enrolment"],
            "family_id": lessons["who"]["family"],
            "student_name": "Dítě 1",
            "course_name": due[0]["course_name"],
            "course_name_cs": "Housle 45 min",
            "course_name_en": "Violin 45 min",
            "lesson_date": "2026-09-07",
            "amount": 390,  # floor(7810 / 20)
            "term_id": town.term1["id"],
        }
    ]
    assert refunds(town) == due
    refused(town.mark(lessons["never"]), 409, "makeup_booked")
    # The unmarked make-up: cancelled after all, the money is due.
    created(town.cancel(lessons["booking"]), 200)
    assert [e["lesson_id"] for e in refunds(town)] == [
        lessons["never"]["id"], lessons["unmarked"]["id"],
    ]


def test_no_make_up_is_restored_after_the_money_back(town):
    town.prices()
    who = town.enrol()
    first = town.lessons()[0]
    created(town.cancel(first), 200)
    booked = created(town.book(who, first["id"], town.makeup_time("2026-09-15")))
    created(town.cancel(booked), 200)
    at("2027-02-01")
    assert [e["lesson_id"] for e in refunds(town)] == [first["id"]]
    refused(town.mark(town.lesson("2026-09-15")), 409, "makeup_booked")


def test_a_new_break_withdraws_its_open_times(town):
    who = town.enrol()
    created(town.cancel(town.lessons()[0]), 200)
    town.makeup_time("2026-09-15")
    kept = town.makeup_time("2026-09-22")
    added = town.post(
        f"/years/{town.year_id}/breaks",
        {"name": "Volno", "start": "2026-09-14", "end": "2026-09-18"},
    )
    created(added)
    assert [t["id"] for t in created(town.get("/makeup-times"), 200)] == [kept["id"]]
    shown = town.family_lessons(who["family"])["entitlements"][0]["times"]
    assert [t["makeup_time_id"] for t in shown] == [kept["id"]]


def test_money_back_waits_for_a_price(town):
    lessons = missed(town)
    at("2027-02-01")
    assert refunds(town) == []
    town.prices()
    assert [e["lesson_id"] for e in refunds(town)] == [lessons["never"]["id"]]
