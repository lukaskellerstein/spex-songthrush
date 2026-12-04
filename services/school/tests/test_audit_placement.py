"""Audit finding 1: a placement can be changed or ended from a date."""

import uuid
from datetime import date

import pytest

from app.models import LessonClash, MonthLock

from .conftest import MONDAY, TUESDAY, WEDNESDAY, at, created, refused
from .test_lessons import MONDAYS, dates, job
from .test_privacy import leave, others, run
from .test_reenrolment import answer, open_round

THURSDAY = 3
BILLED = ("enrolment_id", "term_price", "lessons_total", "lessons_billable")


def change(town, who, since, **new):
    body = {
        "from": since,
        "teacher_id": town.jana,
        "room_id": town.piano_room,
        "weekday": WEDNESDAY,
        "start": "16:00",
        **new,
    }
    return town.post(f"/enrolments/{who['enrolment']}/change", body)


def end(town, who, since):
    return town.post(f"/enrolments/{who['enrolment']}/end", {"from": since})


def by_date(town, **params) -> dict:
    return {row["date"]: row for row in town.lessons(**params)}


def billed(town) -> list:
    return [tuple(e[key] for key in BILLED) for e in town.events("school.enrolment_changed")][-1]


def weeks(rows) -> list:
    from datetime import date

    return [date.fromisoformat(row["date"]).isocalendar()[:2] for row in rows]


def places(town, family) -> list[dict]:
    return created(town.get(f"/families/{family}"), 200)["enrolments"]


def test_finding_1_a_weekly_time_changes_from_a_date_without_touching_money(town):
    town.prices()
    who = town.enrol()
    at("2026-09-15")
    before = by_date(town)
    money = billed(town)
    answer = created(change(town, who, "2026-10-05"), 200)
    assert answer["from"] == "2026-10-05"
    assert answer["enrolment"]["id"] == who["enrolment"]
    after = by_date(town)
    assert {d: r for d, r in after.items() if d < "2026-10-05"} == {
        d: r for d, r in before.items() if d < "2026-10-05"
    }
    ahead = [r for d, r in after.items() if d >= "2026-10-05"]
    assert {(r["start"], r["teacher_id"], r["room_id"]) for r in ahead} == {
        ("16:00", town.jana, town.piano_room)
    }
    # The row of each week moved, and no week has two lessons.
    assert after["2026-10-07"]["id"] == before["2026-10-05"]["id"]
    assert len(set(weeks(ahead))) == len(ahead)
    assert "2026-10-28" not in after  # a holiday Wednesday: that week has none
    assert billed(town) == money
    assert town.application(who["application"])["enrolment"]["changing"] is True
    [told] = town.events("school.placement_changed")
    assert "end_date" not in told["families"][0]
    assert (told["change"], told["from"], told["weekday"], told["time"], told["teacher_name"]) == (
        "moved", "2026-10-05", WEDNESDAY, "16:00", "Jana Malá",
    )
    assert [f["family_id"] for f in told["families"]] == [who["family"]]
    [shown] = places(town, who["family"])
    assert (shown["weekday"], shown["from"], shown["previous"]["weekday"]) == (
        WEDNESDAY, "2026-10-05", MONDAY,
    )

    # Running the job again, and after a break comes and goes, changes nothing.
    ids = [r["id"] for r in town.lessons()]
    job(town, "sync-lessons")
    assert [r["id"] for r in town.lessons()] == ids
    year = created(town.post(
        f"/years/{town.year_id}/breaks",
        {"name": "Volno", "start": "2026-09-21", "end": "2026-10-09"},
    ))
    added = next(b["id"] for b in year["breaks"] if b["start"] == "2026-09-21")
    assert "2026-09-21" not in by_date(town) and "2026-10-07" not in by_date(town)
    assert town.delete(f"/years/{town.year_id}/breaks/{added}").status_code == 204
    assert dates(town.lessons()) == dates(after.values())
    # On the effective day the published teacher is the new one; the money is not.
    at("2026-10-05")
    job(town, "sync-lessons")
    assert town.events("school.enrolment_changed")[-1]["teacher_id"] == town.jana
    assert billed(town) == money
    assert town.application(who["application"])["enrolment"]["changing"] is False


def test_finding_1_money_back_counts_the_lessons_that_were_billed(town):
    town.prices()
    who = town.enrol()
    at("2026-09-15")
    created(change(town, who, "2026-10-05"), 200)
    created(town.cancel(by_date(town)["2026-11-04"], "school"), 200)
    at("2027-02-01")
    job(town, "refunds-due")
    assert [e["amount"] for e in town.events("school.refund_due")] == [390]  # 7810 / 20


def test_finding_1_a_change_keeps_excuses_bookings_and_cancelled_lessons(town):
    who = town.enrol()
    at("2026-09-15")
    before = by_date(town)
    created(town.excuse(who, before["2026-10-05"]), 200)
    offered = town.makeup_time("2026-10-13")
    booking = created(town.book(who, before["2026-10-05"]["id"], offered))
    created(town.cancel(before["2026-10-12"], "school", note="Nemoc"), 200)
    created(town.excuse(who, before["2026-10-26"]), 200)
    cancelled = by_date(town)["2026-10-12"]
    entitled = town.family_lessons(who["family"])["entitlements"]

    created(change(town, who, "2026-10-05"), 200)

    after = by_date(town)
    moved = after["2026-10-07"]
    assert (moved["id"], moved["students"][0]["mark"]) == (before["2026-10-05"]["id"], "excused")
    assert after["2026-10-12"] == cancelled and "2026-10-14" not in after
    # The new day of that week is a holiday: the excused lesson stays where it was.
    kept = after["2026-10-26"]
    assert (kept["id"], kept["start"]) == (before["2026-10-26"]["id"], "15:00")
    assert after["2026-10-13"]["id"] == booking["id"]
    assert town.family_lessons(who["family"])["entitlements"] == entitled


def test_finding_1_make_up_times_are_the_new_teachers_from_the_change(town):
    who = town.enrol()
    at("2026-09-15")
    created(town.cancel(by_date(town)["2026-09-21"], "school"), 200)
    created(change(town, who, "2026-10-05"), 200)
    old_early = town.makeup_time("2026-09-23", start="18:00")
    town.makeup_time("2026-10-13", start="18:00")  # the old teacher, after the change
    new_late = town.makeup_time("2026-10-13", start="19:00", teacher_id=town.jana,
                                room_id=town.piano_room)
    [entitled] = town.family_lessons(who["family"])["entitlements"]
    assert [t["makeup_time_id"] for t in entitled["times"]] == [old_early["id"], new_late["id"]]


def test_finding_1_in_the_middle_of_a_week_the_week_keeps_the_old_time(town):
    who = town.enrol()
    at("2026-09-15")
    # Monday 5.10. lies before the date.
    assert created(change(town, who, "2026-10-06"), 200)["from"] == "2026-10-12"
    after = by_date(town)
    assert after["2026-10-05"]["start"] == "15:00" and "2026-10-07" not in after
    assert after["2026-10-14"]["start"] == "16:00"


def test_finding_1_a_second_change_replaces_the_later_history(town):
    who = town.enrol()
    at("2026-09-15")
    created(change(town, who, "2026-11-02"), 200)
    created(change(town, who, "2026-10-05", weekday=TUESDAY, start="18:00"), 200)
    after = by_date(town)
    assert [after[d]["start"] for d in ("2026-09-21", "2026-10-06", "2026-11-03")] == [
        "15:00", "18:00", "18:00",
    ]
    assert len(set(weeks(after.values()))) == len(after)
    job(town, "sync-lessons")
    assert dates(town.lessons()) == dates(after.values())


def test_finding_1_a_change_is_refused_and_nothing_changes(town):
    who = town.enrol()
    town.enrol(2, weekday=WEDNESDAY, start="16:00", teacher_id=town.jana,
               room_id=town.piano_room)
    at("2026-09-15")
    before = town.lessons()
    refused(change(town, who, "2026-10-05"), 409, "teacher_busy")
    refused(change(town, who, "2026-10-05", teacher_id=town.petr), 409, "room_busy")
    refused(change(town, who, "2026-10-05", start="08:00"), 422, "outside_hours")
    refused(change(town, who, "2026-09-14"), 422, "change_date_invalid")
    refused(change(town, who, "2027-02-01"), 422, "change_date_invalid")
    same = dict(teacher_id=town.petr, room_id=town.plain_room, weekday=MONDAY, start="15:00")
    refused(change(town, who, "2026-10-05", **same), 409, "nothing_changes")
    with town.db.session() as session:
        session.add(MonthLock(month="2026-10"))
    refused(change(town, who, "2026-10-05", start="18:00"), 409, "month_closed")
    refused(end(town, who, "2026-10-05"), 409, "month_closed")
    assert [r["id"] for r in town.lessons()] == [r["id"] for r in before]
    assert town.events("school.placement_changed") == []
    at("2027-01-26")
    refused(change(town, who, "2027-01-26"), 409, "no_lessons_left")


def test_finding_1_a_group_moves_with_its_members(town):
    town.prices(groups={town.songbirds: 3200})
    group = town.group()
    one = town.member(1, group)
    two = town.member(2, group)
    at("2026-09-15", "10:00")
    refused(change(town, one, "2026-10-05"), 409, "enrolment_in_group")
    counts = {
        e["enrolment_id"]: (e["term_price"], e["lessons_total"], e["lessons_billable"])
        for e in town.events("school.enrolment_changed")
    }
    before = by_date(town)
    body = {"from": "2026-10-05", "teacher_id": town.petr, "room_id": town.hall,
            "weekday": THURSDAY, "start": "17:00"}
    answer = created(town.post(f"/groups/{group['id']}/change", body), 200)
    assert (answer["from"], answer["group"]["weekday"], answer["group"]["from"]) == (
        "2026-10-05", THURSDAY, "2026-10-05",
    )
    after = by_date(town)
    assert after["2026-09-29"]["id"] == before["2026-09-29"]["id"]
    moved = after["2026-10-08"]
    assert (moved["id"], moved["teacher_id"], moved["start"]) == (
        before["2026-10-06"]["id"], town.petr, "17:00",
    )
    assert {s["student_id"] for s in moved["students"]} == {one["student"], two["student"]}
    assert len(set(weeks(after.values()))) == len(after)
    for event in town.events("school.enrolment_changed"):
        assert (event["term_price"], event["lessons_total"], event["lessons_billable"]) == counts[
            event["enrolment_id"]
        ]
    [told] = town.events("school.placement_changed")
    assert {f["family_id"] for f in told["families"]} == {one["family"], two["family"]}
    job(town, "sync-lessons")
    assert dates(town.lessons()) == dates(after.values())
    # The old time is free from the change on, and still held before it.
    refused(town.post("/groups", town.group_body(weekday=THURSDAY, start="17:00",
                                                 teacher_id=town.petr)), 409, "teacher_busy")
    town.group(weekday=TUESDAY, start="18:00")
    # A new offer cannot start before the time shown applies.
    created(town.post(f"/families/{two['family']}/left"), 200)
    refused(town.group_offer(town.songbird(3), group, "2026-09-22"), 422, "start_date_invalid")
    created(town.group_offer(town.songbird(4), group, "2026-10-08"))
    refused(town.post(f"/groups/{group['id']}/change", {**body, "start": "18:00"}), 409,
            "group_has_offers")


def test_finding_1_a_group_with_a_trial_ahead_does_not_change(town):
    group = town.group()
    created(town.trial(town.songbird(3), date="2026-09-08", start="16:00",
                       teacher_id=town.jana, room_id=town.hall))
    body = {"from": "2026-10-05", "teacher_id": town.petr, "room_id": town.hall,
            "weekday": THURSDAY, "start": "17:00"}
    refused(town.post(f"/groups/{group['id']}/change", body), 409, "group_has_offers")


def test_finding_1_a_moved_group_lesson_takes_the_new_teacher(town):
    group = town.group()
    town.member(1, group)
    at("2026-09-15", "10:00")
    created(town.cancel(by_date(town)["2026-09-22"], "school"), 200)
    body = {"from": "2026-10-05", "teacher_id": town.petr, "room_id": town.hall,
            "weekday": THURSDAY, "start": "17:00"}
    created(town.post(f"/groups/{group['id']}/change", body), 200)
    source = by_date(town)["2026-09-22"]
    moved = created(town.post(f"/lessons/{source['id']}/move",
                              {"date": "2026-10-09", "start": "14:00", "room_id": town.hall}))
    assert moved["teacher_id"] == town.petr


def test_finding_1_an_enrolment_ends_from_a_date(town):
    town.prices()
    who = town.enrol()
    at("2026-09-15")
    before = by_date(town)
    created(town.excuse(who, before["2026-09-21"]), 200)
    booking = created(
        town.book(who, before["2026-09-21"]["id"], town.makeup_time("2026-11-10"))
    )
    created(town.cancel(before["2026-11-09"], "school"), 200)
    created(town.excuse(who, before["2026-11-16"]), 200)
    later = created(
        town.book(who, before["2026-11-09"]["id"], town.makeup_time("2026-12-08"))
    )
    refused(end(town, who, "2026-09-14"), 422, "change_date_invalid")

    answer = created(end(town, who, "2026-11-01"), 200)

    assert answer["end_date"] == "2026-11-01"
    rows = by_date(town)
    kept = [d for d in MONDAYS if d < "2026-11-01"]
    # The cancelled lesson stays as history; the booking of an earlier lesson stays.
    assert sorted(rows) == sorted([*kept, "2026-11-09", "2026-11-10", "2026-12-08"])
    assert rows["2026-11-10"]["id"] == booking["id"] and booking["status"] == "scheduled"
    assert (rows["2026-12-08"]["id"], rows["2026-12-08"]["status"]) == (later["id"], "cancelled")
    assert town.family_lessons(who["family"])["entitlements"] == []
    event = town.events("school.enrolment_changed")[-1]
    assert (event["status"], event["end_date"], event["lessons_total"],
            event["lessons_billable"]) == ("active", "2026-11-01", 20, len(kept))
    [told] = town.events("school.placement_changed")
    assert (told["change"], told["from"]) == ("ended", "2026-11-01")
    refused(end(town, who, "2026-11-02"), 422, "change_date_invalid")  # only earlier

    ids = [r["id"] for r in town.lessons()]
    at("2026-11-02")
    job(town, "sync-lessons")
    assert [r["id"] for r in town.lessons()] == ids
    assert town.events("school.enrolment_changed")[-1]["status"] == "ended"
    [shown] = places(town, who["family"])
    assert (shown["status"], shown["end_date"]) == ("ended", "2026-11-01")
    refused(change(town, who, "2026-11-09"), 409, "enrolment_ended")
    # No money back, also not for the cancelled lesson after the end.
    at("2027-02-01")
    job(town, "refunds-due")
    assert town.events("school.refund_due") == []


def test_finding_1_ending_today_keeps_the_lesson_under_way(town):
    who = town.enrol()
    at("2026-09-14", "15:10")
    assert created(end(town, who, "2026-09-14"), 200)["end_date"] == "2026-09-15"
    assert dates(town.lessons()) == ["2026-09-07", "2026-09-14"]
    [event] = town.events("school.enrolment_changed")[-1:]
    assert event["lessons_billable"] == 2


def test_finding_1_lessons_of_a_deactivated_teacher_are_flagged(town):
    town.enrol()
    created(town.trial(town.applicant(2), date="2026-09-08"))
    at("2026-09-01")
    assert created(town.get("/attention"), 200)["inactive_teacher"] == []
    town.teacher_event(town.petr, version=2, name="Petr Dvořák", active=False)
    flagged = created(town.get("/attention"), 200)["inactive_teacher"]
    assert {(one["kind"], one["teacher_name"]) for one in flagged} == {
        ("lesson", "Petr Dvořák"), ("trial", "Petr Dvořák"),
    }
    assert {row["teacher_active"] for row in town.lessons()} == {False}


def test_finding_1_a_booking_with_a_teacher_who_left_goes_with_the_change(town):
    who = town.enrol()
    at("2026-09-15")
    created(town.cancel(by_date(town)["2026-09-21"], "school"), 200)
    booking = created(
        town.book(who, by_date(town)["2026-09-21"]["id"], town.makeup_time("2026-10-13"))
    )
    town.teacher_event(town.petr, version=2, name="Petr Dvořák", active=False)
    created(change(town, who, "2026-10-05"), 200)
    gone = by_date(town)["2026-10-13"]
    assert (gone["id"], gone["status"], gone["cancelled_by"]) == (
        booking["id"], "cancelled", "school",
    )
    assert len(town.family_lessons(who["family"])["entitlements"]) == 1


def test_finding_1_a_family_that_leaves_loses_what_an_end_date_kept(town):
    who = town.enrol()
    at("2026-09-15")
    created(town.cancel(by_date(town)["2026-09-21"], "school"), 200)
    created(town.book(who, by_date(town)["2026-09-21"]["id"], town.makeup_time("2026-11-10")))
    created(end(town, who, "2026-10-01"), 200)
    created(town.post(f"/families/{who['family']}/left"), 200)
    assert by_date(town)["2026-11-10"]["status"] == "cancelled"
    refused(end(town, who, "2026-09-20"), 409, "enrolment_ended")


def test_finding_1_history_and_clashes_are_exported_and_erased_with_the_family(town):
    town.prices()
    who = town.enrol()
    at("2026-09-08")
    created(change(town, who, "2026-10-05"), 200)
    with town.db.session() as session:
        session.add(
            LessonClash(
                enrolment_id=uuid.UUID(who["enrolment"]),
                date=date(2026, 11, 4),
                code="room_busy",
            )
        )
    mine = others(town, who)
    assert (len(mine["past_slots"]), len(mine["lesson_clashes"])) == (1, 1)
    leave(town, who)
    at("2027-09-10", "03:00")
    run(town)
    mine = others(town, who)
    assert mine["past_slots"] == mine["lesson_clashes"] == []


def test_finding_1_an_enrolment_of_a_finished_term_is_not_a_current_place(town):
    town.prices()
    who = town.enrol()
    at("2027-01-31")
    assert [p["id"] for p in places(town, who["family"])] == [who["enrolment"]]
    at("2027-02-01")
    assert places(town, who["family"]) == []


def billable(town, who) -> int:
    return [
        e["lessons_billable"]
        for e in town.events("school.enrolment_changed")
        if e["enrolment_id"] == who["enrolment"]
    ][-1]


def test_finding_1_a_later_weekday_keeps_the_last_week_before_an_end(town):
    town.prices()
    who = town.enrol()
    at("2026-09-15")
    created(end(town, who, "2026-11-10"), 200)  # the Monday of that week is had
    count = billable(town, who)
    created(change(town, who, "2026-10-05"), 200)
    last = by_date(town)["2026-11-11"]
    assert [s["student_id"] for s in last["students"]] == [who["student"]]
    assert max(by_date(town)) == "2026-11-11"
    assert billable(town, who) == count
    [shown] = places(town, who["family"])
    assert shown["end_date"] == "2026-11-12"
    [told] = [e for e in town.events("school.placement_changed") if e["change"] == "moved"]
    assert [f.get("end_date") for f in told["families"]] == ["2026-11-12"]


def test_finding_1_a_group_member_keeps_the_last_week_before_an_end(town):
    town.prices(groups={town.songbirds: 3200})
    group = town.group()  # Tuesdays
    one = town.member(1, group)
    two = town.member(2, group)
    at("2026-09-15", "10:00")
    created(end(town, one, "2026-11-11"), 200)  # the Tuesday of that week is had
    count = billable(town, one)
    body = {"from": "2026-10-05", "teacher_id": town.petr, "room_id": town.hall,
            "weekday": THURSDAY, "start": "17:00"}
    created(town.post(f"/groups/{group['id']}/change", body), 200)
    rows = by_date(town)
    assert {s["student_id"] for s in rows["2026-11-12"]["students"]} == {
        one["student"], two["student"],
    }
    assert [s["student_id"] for s in rows["2026-11-19"]["students"]] == [two["student"]]
    assert billable(town, one) == count
    [told] = [e for e in town.events("school.placement_changed") if e["change"] == "moved"]
    assert {f["family_id"]: f.get("end_date") for f in told["families"]} == {
        one["family"]: "2026-11-13", two["family"]: None,
    }


FRIDAY = 4


def week_has_what_is_billed(town, who, monday, lessons, end_date):
    """The week of `monday` has `lessons` and is billed exactly if it has one; ending again
    from its Monday takes just that away."""
    [shown] = places(town, who["family"])
    assert shown["end_date"] == end_date
    week = date.fromisoformat(monday).isocalendar()[:2]
    rows = town.lessons(to="2027-07-31")
    had = [r["date"] for r in rows if date.fromisoformat(r["date"]).isocalendar()[:2] == week]
    assert had == lessons
    assert max(r["date"] for r in rows) < end_date
    count = billable(town, who)
    if monday < end_date:
        created(end(town, who, monday), 200)
    assert count - billable(town, who) == len(lessons)


def test_finding_1_a_lesson_had_before_the_end_stays_had_and_billed(town):
    town.prices()
    who = town.enrol(weekday=THURSDAY)
    at("2026-09-15")
    created(change(town, who, "2026-10-05", weekday=TUESDAY), 200)  # billed on Thursdays
    created(end(town, who, "2026-11-11"), 200)  # after that Tuesday, before that Thursday
    count = billable(town, who)
    created(change(town, who, "2026-10-19", weekday=FRIDAY), 200)
    assert billable(town, who) == count
    week_has_what_is_billed(town, who, "2026-11-09", ["2026-11-13"], "2026-11-14")


def test_finding_1_a_holiday_on_the_old_day_does_not_move_the_end(town):
    town.prices()
    who = town.enrol()  # Mondays; 28. 9. is a holiday
    at("2026-09-15")
    created(end(town, who, "2026-09-29"), 200)
    count = billable(town, who)
    created(change(town, who, "2026-09-21"), 200)  # to Wednesdays
    assert billable(town, who) == count
    week_has_what_is_billed(town, who, "2026-09-28", [], "2026-09-29")


def test_finding_1_a_new_day_after_the_term_does_not_move_the_end(town):
    town.prices()
    who = town.enrol(start_date="2027-02-01")
    at("2026-09-15")
    created(end(town, who, "2027-06-29"), 200)  # the Tuesday of the term's last week
    created(change(town, who, "2027-02-01", weekday=FRIDAY), 200)
    [shown] = places(town, who["family"])
    assert shown["end_date"] == "2027-06-29"  # Friday 2. 7. is after the term
    assert max(r["date"] for r in town.lessons(to="2027-07-31")) == "2027-06-25"


def test_finding_1_a_holiday_on_the_new_day_does_not_move_the_end(town):
    town.prices()
    who = town.enrol()
    at("2026-09-15")
    created(end(town, who, "2026-11-17"), 200)  # Tuesday 17. 11., a holiday
    count = billable(town, who)
    created(change(town, who, "2026-10-05", weekday=TUESDAY), 200)
    assert billable(town, who) == count - 1
    week_has_what_is_billed(town, who, "2026-11-16", [], "2026-11-17")


def test_finding_1_an_earlier_weekday_adds_no_lesson_to_the_week_of_the_end(town):
    town.prices()
    who = town.enrol(weekday=WEDNESDAY)
    at("2026-09-15")
    created(end(town, who, "2026-11-10"), 200)  # that Wednesday is not had
    count = billable(town, who)
    created(change(town, who, "2026-10-05", weekday=MONDAY), 200)
    assert billable(town, who) == count
    week_has_what_is_billed(town, who, "2026-11-09", [], "2026-11-09")


@pytest.mark.parametrize(
    "billed_on,now_on,lessons",
    [(MONDAY, FRIDAY, []), (FRIDAY, MONDAY, ["2026-11-02"])],
)
def test_finding_1_an_end_set_after_a_change_bills_the_lesson_that_is_had(
    town, billed_on, now_on, lessons
):
    town.prices()
    who = town.enrol(weekday=billed_on)
    at("2026-09-15")
    created(change(town, who, "2026-10-05", weekday=now_on), 200)
    created(end(town, who, "2026-11-04"), 200)  # a Wednesday
    week_has_what_is_billed(town, who, "2026-11-02", lessons, "2026-11-04")


def test_finding_1_ending_again_from_earlier_counts_by_the_lesson_day(town):
    town.prices()
    who = town.enrol()
    at("2026-09-15")
    created(change(town, who, "2026-10-05", weekday=FRIDAY), 200)
    created(end(town, who, "2026-12-09"), 200)
    created(end(town, who, "2026-11-04"), 200)  # before that week's Friday
    week_has_what_is_billed(town, who, "2026-11-02", [], "2026-11-04")


def test_finding_1_the_application_shows_the_place_of_the_term_now_in_force(town):
    town.prices()
    who = town.enrol()

    def shown():
        row = town.application(who["application"])["enrolment"]
        return row["id"], row["start_date"]

    created(open_round(town), 200)
    created(answer(town, who, "confirm"), 200)
    assert shown() == (who["enrolment"], "2026-09-07")  # before any term has started
    at("2027-01-31")
    assert shown() == (who["enrolment"], "2026-09-07")
    at("2027-02-01")
    assert shown()[0] != who["enrolment"] and shown()[1] == "2027-02-01"


def entitled(town, who) -> int:
    return len(town.family_lessons(who["family"])["entitlements"])


def test_finding_1_a_cancelled_lesson_after_the_end_is_not_billed(town):
    """The cancelled Friday stays after a move to Mondays: it, not the Monday that week
    never gets, says whether the week is billed."""
    town.prices()
    who = town.enrol(weekday=FRIDAY)
    at("2026-09-15")
    created(town.cancel(by_date(town)["2026-11-13"], "teacher"), 200)
    created(change(town, who, "2026-10-05", weekday=MONDAY), 200)
    created(end(town, who, "2026-11-16"), 200)
    count = billable(town, who)
    assert entitled(town, who) == 1
    created(end(town, who, "2026-11-12"), 200)  # before the cancelled Friday
    assert entitled(town, who) == 0
    assert billable(town, who) == count - 1


def test_finding_1_a_cancelled_lesson_before_the_end_stays_billed(town):
    town.prices()
    who = town.enrol()
    at("2026-09-15")
    created(town.cancel(by_date(town)["2026-11-09"], "teacher"), 200)
    created(change(town, who, "2026-10-05", weekday=FRIDAY), 200)
    created(end(town, who, "2026-11-11"), 200)  # after the cancelled Monday
    count = billable(town, who)
    assert entitled(town, who) == 1
    created(end(town, who, "2026-11-09"), 200)
    assert entitled(town, who) == 0
    assert billable(town, who) == count - 1


def test_finding_1_a_week_with_a_cancelled_lesson_does_not_move_the_end(town):
    town.prices()
    who = town.enrol()
    at("2026-09-15")
    created(town.cancel(by_date(town)["2026-11-09"], "teacher"), 200)
    created(end(town, who, "2026-11-10"), 200)
    count = billable(town, who)
    created(change(town, who, "2026-10-05"), 200)  # to Wednesdays
    [shown] = places(town, who["family"])
    assert shown["end_date"] == "2026-11-10"
    assert billable(town, who) == count
    [told] = [e for e in town.events("school.placement_changed") if e["change"] == "moved"]
    assert "end_date" not in told["families"][0]


def test_finding_1_a_restored_lesson_on_the_old_day_is_billed(town):
    town.prices()
    who = town.enrol()
    at("2026-09-15")
    created(town.cancel(by_date(town)["2026-11-09"], "teacher"), 200)
    created(end(town, who, "2026-11-10"), 200)
    count = billable(town, who)
    created(change(town, who, "2026-10-05"), 200)  # the Monday stays, no Wednesday
    at("2026-11-09", "18:00")
    created(town.mark(by_date(town)["2026-11-09"]), 200)  # it did take place
    job(town, "sync-lessons")
    assert billable(town, who) == count
