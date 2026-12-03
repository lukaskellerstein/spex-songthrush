"""Audit findings 3, 4, 5, 6, 8, 19 and 27: trials, clashing dates, late acceptance,
restoring, excused make-ups, bulk cancelling and the office's excuse."""

from datetime import date, time

from app.models import Trial

from .conftest import MONDAY, TUESDAY, at, created, refused
from .test_lessons import MONDAYS, bulk, dates, forget_lessons, job, to_move

RANGE = "?from=2026-09-01&to=2027-06-30"


def trials(town, role="office", user_id=None) -> list[dict]:
    return created(town.get("/trials" + RANGE, role=role, user_id=user_id), 200)


def by_date(town, **params) -> dict:
    return {row["date"]: row for row in town.lessons(**params)}


def attention(town) -> dict:
    return created(town.get("/attention"), 200)


def clashing_trial(town, application_id, day, start="15:00", teacher=None, room=None) -> None:
    """A trial written past the placement checks, to make a generated date clash."""
    with town.db.session() as session:
        session.add(
            Trial(
                application_id=application_id,
                date=date.fromisoformat(day),
                starts_at=time.fromisoformat(start),
                minutes=45,
                teacher_id=teacher or town.petr,
                room_id=room or town.plain_room,
                cancelled=False,
            )
        )


def entitled(town, who) -> list[str]:
    return [e["date"] for e in town.family_lessons(who["family"])["entitlements"]]


# --- finding 3: trials -------------------------------------------------------------------


def test_finding_3_trials_show_in_timetables_and_the_pupil_list(town):
    application = town.applicant(1)
    created(town.trial(application, date="2026-09-07"))
    [row] = trials(town)
    assert (row["date"], row["start"], row["teacher_id"], row["student"]["name"]) == (
        "2026-09-07", "15:00", town.petr, "Dítě 1",
    )
    assert row["student"]["family_id"] == application["family"]["id"]
    [mine] = trials(town, "teacher", town.petr)
    assert mine["id"] == row["id"] and "family_id" not in mine["student"]
    assert trials(town, "teacher", town.jana) == []
    [pupil] = created(town.get("/teaching/students", role="teacher", user_id=town.petr), 200)
    assert (pupil["name"], pupil["trial"], pupil["email"]) == ("Dítě 1", True, "family1@home.test")
    other = "?from=2026-09-01&to=2026-09-30&building_id=" + town.garden["id"]
    assert created(town.get("/trials" + other), 200) == []


def test_finding_3_bulk_cancel_cancels_trials_and_mails_the_family(town):
    first, second = town.applicant(1, language="en"), town.applicant(2)
    created(town.trial(first, date="2026-09-07", start="13:00"))
    created(town.trial(second, date="2026-09-07", start="17:00"))
    at("2026-09-07", "14:00")  # the first has started
    answer = created(bulk(town, "2026-09-07", "2026-09-07"), 200)
    assert (answer["trials"], answer["cancelled"]) == (1, 0)
    assert [row["start"] for row in trials(town)] == ["13:00"]
    [told] = town.events("school.lesson_cancelled")
    assert told["same_day"] is True and told["starts_at"] == "2026-09-07T17:00:00+02:00"
    assert told["families"][0]["course_name"] == "Housle (zkušební lekce)"


def test_finding_3_a_new_break_cancels_the_trials_it_covers(town):
    created(town.trial(town.applicant(1, language="en"), date="2026-09-07"))
    created(town.post(f"/years/{town.year_id}/breaks",
                      {"name": "Volno", "start": "2026-09-07", "end": "2026-09-08"}))
    assert trials(town) == []
    [told] = town.events("school.lesson_cancelled")
    assert told["families"][0]["course_name"] == "Violin (trial lesson)"
    assert told["teacher_name"] == "Petr Dvořák"


# --- finding 4: dates that clash ---------------------------------------------------------


def test_finding_4_a_clashing_date_is_cancelled_by_the_school_and_listed(town):
    town.prices()
    who = town.enrol()
    forget_lessons(town)
    clashing_trial(town, town.applicant(2)["id"], "2026-09-14")
    job(town, "sync-lessons")
    rows = by_date(town)
    assert dates(rows.values()) == MONDAYS
    assert (rows["2026-09-14"]["status"], rows["2026-09-14"]["cancelled_by"]) == (
        "cancelled", "school",
    )
    assert entitled(town, who) == ["2026-09-14"]
    [told] = town.events("school.lesson_cancelled")
    assert [f["family_id"] for f in told["families"]] == [who["family"]]
    [listed] = attention(town)["clashes"]
    assert (listed["date"], listed["code"], listed["student_name"]) == (
        "2026-09-14", "teacher_busy", "Dítě 1",
    )
    job(town, "sync-lessons")
    assert len(town.events("school.lesson_cancelled")) == 1
    assert len(attention(town)["clashes"]) == 1


def test_finding_4_a_group_clash_makes_a_cancelled_lesson_to_move(town):
    town.group_course("Zpěváčci", size_limit=3)
    group = town.group()
    first, second = town.songbird(1), town.songbird(3)
    for application in (first, second):
        created(town.group_offer(application, group))
    clashing_trial(town, town.applicant(2)["id"], "2026-09-15", "16:00", town.jana,
                   town.piano_room)
    created(town.answer(first, "accept"), 200)
    row = by_date(town)["2026-09-15"]
    assert (row["status"], row["cancelled_by"]) == ("cancelled", "school")
    assert [r["id"] for r in to_move(town)] == [row["id"]]
    [told] = town.events("school.lesson_cancelled")
    assert [f["family_id"] for f in told["families"]] == [first["family"]["id"]]
    assert attention(town)["clashes"] == []  # it is on the to-move list
    # A member who joins the cancelled lesson is told, alone.
    created(town.answer(second, "accept"), 200)
    last = town.events("school.lesson_cancelled")[-1]
    assert [f["family_id"] for f in last["families"]] == [second["family"]["id"]]


def test_finding_4_a_group_member_busy_elsewhere_is_listed_only(town):
    group = town.group()
    town.member(1, group)
    application = town.songbird(2)
    created(town.group_offer(application, group))
    clashing_trial(town, application["id"], "2026-09-15", "16:00", town.petr)
    created(town.answer(application, "accept"), 200)
    row = by_date(town)["2026-09-15"]
    assert row["status"] == "scheduled" and len(row["students"]) == 1
    assert town.events("school.lesson_cancelled") == []
    [listed] = attention(town)["clashes"]
    assert (listed["code"], listed["student_name"]) == ("student_busy", "Dítě 2")


# --- finding 5: accepting late -----------------------------------------------------------


def accepted_at(town, day, clock_time="12:00"):
    application = town.applicant(1)
    created(town.offer(application))  # Mondays 15:00 from 7.9.
    at(day, clock_time)
    return application, town.answer(application, "accept")


def test_finding_5_an_old_offer_starts_today_not_in_the_past(town):
    town.prices()
    application, response = accepted_at(town, "2026-09-16")
    assert created(response, 200)["enrolment"]["start_date"] == "2026-09-16"
    assert dates(town.lessons())[0] == "2026-09-21"
    assert town.events("school.enrolment_changed")[-1]["lessons_billable"] == len(MONDAYS) - 2


def test_finding_5_once_todays_lesson_began_it_starts_tomorrow(town):
    application, response = accepted_at(town, "2026-09-21", "15:30")
    assert created(response, 200)["enrolment"]["start_date"] == "2026-09-22"
    assert dates(town.lessons())[0] == "2026-10-05"


def test_finding_5_no_lesson_left_is_refused(town):
    application, response = accepted_at(town, "2027-01-26")
    refused(response, 409, "no_lessons_left")
    assert town.application(application["id"])["status"] == "offered"
    assert town.lessons() == []


# --- finding 6: restoring ----------------------------------------------------------------


def test_finding_6_only_the_office_restores_a_school_cancellation(town):
    who = town.enrol()
    lesson = by_date(town)["2026-09-07"]
    created(town.cancel(lesson, "school"), 200)
    at("2026-09-07", "16:00")
    refused(town.mark(lesson, role="teacher", user_id=town.petr), 409, "restore_office_only")
    assert by_date(town)["2026-09-07"]["status"] == "cancelled"
    assert town.events("school.lesson_restored") == []
    assert created(town.mark(lesson), 200)["status"] == "scheduled"
    [told] = town.events("school.lesson_restored")
    assert (told["lesson_id"], told["teacher_name"]) == (lesson["id"], "Petr Dvořák")
    assert [f["family_id"] for f in told["families"]] == [who["family"]]


def test_finding_6_a_teacher_still_takes_back_an_own_cancellation(town):
    town.enrol()
    at("2026-09-07", "16:00")
    lesson = by_date(town)["2026-09-07"]
    created(town.cancel(lesson, "teacher", role="teacher", user_id=town.petr), 200)
    created(town.mark(lesson, role="teacher", user_id=town.petr), 200)
    assert town.events("school.lesson_restored") == []


# --- finding 8: excused make-ups of cancelled lessons ------------------------------------


def made_up(town):
    """A teacher-cancelled lesson of 7.9. with a make-up on 15.9., now under way."""
    town.prices()
    who = town.enrol()
    source = by_date(town)["2026-09-07"]
    created(town.cancel(source), 200)
    booking = created(town.book(who, source["id"], town.makeup_time("2026-09-15")))
    at("2026-09-15", "17:10")
    return who, source, town.lesson("2026-09-15")


def test_finding_8_an_excused_make_up_gives_the_entitlement_back(town):
    who, source, booking = made_up(town)
    assert entitled(town, who) == []
    created(town.mark(booking, "excused"), 200)
    assert entitled(town, who) == ["2026-09-07"]
    again = created(town.book(who, source["id"], town.makeup_time("2026-09-22")))
    assert again["id"] != booking["id"]


def test_finding_8_attended_and_not_excused_use_it_up(town):
    who, _, booking = made_up(town)
    for mark in ("attended", "not_excused"):
        created(town.mark(booking, mark), 200)
        assert entitled(town, who) == []


def test_finding_8_unused_after_all_the_money_is_due(town):
    who, source, booking = made_up(town)
    created(town.mark(booking, "excused"), 200)
    at("2027-02-01")
    job(town, "refunds-due")
    assert [e["lesson_id"] for e in town.events("school.refund_due")] == [source["id"]]
    refused(town.mark(booking, "attended"), 409, "makeup_booked")


def test_finding_8_marking_it_used_again_cancels_a_second_booking(town):
    who, source, booking = made_up(town)
    created(town.mark(booking, "excused"), 200)
    second = created(town.book(who, source["id"], town.makeup_time("2026-09-22")))
    created(town.mark(booking, "attended"), 200)
    row = town.lesson("2026-09-22")
    assert (row["id"], row["status"], row["cancelled_by"]) == (second["id"], "cancelled", "school")
    assert entitled(town, who) == []


def test_finding_8_a_second_booking_already_taken_refuses_the_re_mark(town):
    who, source, booking = made_up(town)
    created(town.mark(booking, "excused"), 200)
    created(town.book(who, source["id"], town.makeup_time("2026-09-22")))
    at("2026-09-22", "17:10")
    refused(town.mark(booking, "attended"), 409, "makeup_booked")


def test_finding_8_a_make_up_of_an_excused_lesson_stays_used(town):
    town.prices()
    who = town.enrol()
    source = by_date(town)["2026-09-07"]
    created(town.excuse(who, source), 200)
    created(town.book(who, source["id"], town.makeup_time("2026-09-15")))
    at("2026-09-15", "17:10")
    created(town.mark(town.lesson("2026-09-15"), "excused"), 200)
    assert entitled(town, who) == []


# --- finding 19: bulk cancelling on the day ----------------------------------------------


def today_town(town):
    town.enrol(1, start="13:00")
    town.enrol(2, start="17:00")
    at("2026-09-07", "14:00")


def test_finding_19_started_lessons_are_skipped_and_counted(town):
    today_town(town)
    answer = created(bulk(town, "2026-09-07", "2026-09-07"), 200)
    assert (answer["cancelled"], answer["started_skipped"]) == (1, 1)
    assert [r["status"] for r in town.lessons(to="2026-09-07")] == ["scheduled", "cancelled"]


def test_finding_19_included_started_lessons_send_no_sms(town):
    today_town(town)
    answer = created(bulk(town, "2026-09-07", "2026-09-07", include_started=True), 200)
    assert (answer["cancelled"], answer["started_skipped"]) == (2, 0)
    assert [e["same_day"] for e in town.events("school.lesson_cancelled")] == [False, True]


# --- finding 27: the office excuses ------------------------------------------------------


def office_excuse(town, who, lesson, role="office", user_id=None):
    return town.call(role, "POST", f"/lessons/{lesson['id']}/excuse", user_id,
                     json={"student_id": who["student"]})


def test_finding_27_the_office_excuses_by_the_parents_rule(town):
    town.prices()
    who = town.enrol()
    at("2026-09-06", "10:00")
    rows = by_date(town)
    late, early = rows["2026-09-07"], rows["2026-09-14"]
    assert (late["excuse_in_time"], early["excuse_in_time"]) == (True, True)
    refused(office_excuse(town, who, early, "teacher", town.petr), 403, "forbidden")
    [shown] = created(office_excuse(town, who, early), 200)["students"]
    assert (shown["mark"], shown["marked_by"]) == ("excused", "parent")
    assert entitled(town, who) == ["2026-09-14"]
    refused(office_excuse(town, who, early), 409, "already_excused")
    at("2026-09-07", "10:00")
    assert created(office_excuse(town, who, late), 200)["students"][0]["mark"] == "not_excused"
    at("2026-09-21", "15:00")
    refused(office_excuse(town, who, rows["2026-09-21"]), 409, "lesson_started")
    created(town.cancel(rows["2026-10-05"]), 200)
    refused(office_excuse(town, who, rows["2026-10-05"]), 409, "lesson_cancelled")


def test_finding_27_a_booked_make_up_is_cancelled_not_excused(town):
    who = town.enrol()
    created(town.cancel(by_date(town)["2026-09-07"]), 200)
    booking = created(
        town.book(who, by_date(town)["2026-09-07"]["id"], town.makeup_time("2026-09-15"))
    )
    refused(office_excuse(town, who, booking), 409, "lesson_is_makeup")
