"""Trials, offers, group slots and the clash rules over the whole term."""

import threading
import uuid

from .conftest import MONDAY, TUESDAY, WEDNESDAY, created, refused


def status(town, application) -> str:
    return town.application(application["id"])["status"]


# --- trials ------------------------------------------------------------------------------


def test_invitation_to_a_trial(town):
    application = town.applicant(1)
    shown = created(town.trial(application))
    assert shown["status"] == "new"  # a trial changes no state
    assert {k: shown["trial"][k] for k in ("date", "start", "minutes", "room", "building")} == {
        "date": "2026-09-07",
        "start": "15:00",
        "minutes": 45,
        "room": "Malá",
        "building": "Hlavní budova",
    }
    seen = town.as_parent(application["family"]["id"], "GET", "/family").json()
    assert seen["applications"][0]["trial"]["teacher_name"] == "Petr Dvořák"
    assert town.events("school.trial_invited") == [
        {
            "trial_id": shown["trial"]["id"],
            "family_id": application["family"]["id"],
            "student_name": "Dítě 1",
            "course_name": "Housle",
            "teacher_name": "Petr Dvořák",
            "starts_at": "2026-09-07T15:00:00+02:00",
            "minutes": 45,
            "room": "Malá",
            "building": "Hlavní budova",
        }
    ]


def test_a_new_invitation_replaces_the_old(town):
    one, two = town.applicant(1), town.applicant(2)
    created(town.trial(one))
    # Overlapping its own earlier invitation is no clash.
    moved = created(town.trial(one, start="15:15"))
    assert moved["trial"]["start"] == "15:15"
    assert len(town.events("school.trial_invited")) == 2
    refused(town.trial(two, start="15:30"), 409, "teacher_busy")
    created(town.trial(two, start="14:30", minutes=45))  # the old 15:00 no longer holds


def test_a_refused_invitation_keeps_the_old_one(town):
    application = town.applicant(1)
    first = created(town.trial(application))
    refused(town.trial(application, start="12:00"), 422, "outside_hours")
    assert town.application(application["id"])["trial"] == first["trial"]


def test_trial_dates(town):
    application = town.applicant(1)
    refused(town.trial(application, date="2026-09-28"), 422, "not_teaching_day")  # holiday
    refused(town.trial(application, date="2026-10-29"), 422, "not_teaching_day")  # break
    refused(town.trial(application, date="2026-08-17"), 422, "date_in_past")
    refused(town.trial(application, date="2026-08-20", start="09:00"), 422, "date_in_past")
    refused(town.trial(application, date="2026-09-05"), 422, "outside_hours")  # Saturday
    assert town.events("school.trial_invited") == []


# --- placement refusals ------------------------------------------------------------------


def placements(town):
    """(name, call with changes) for each of the three things that are placed."""
    violin, singer = town.applicant(1), town.applicant(2)
    return [
        ("trial", lambda **c: town.trial(violin, **c)),
        ("offer", lambda **c: town.offer(singer, **c)),
        ("group", lambda **c: town.post("/groups", town.group_body(**{
            "teacher_id": town.petr, "room_id": town.hall, "weekday": MONDAY, "start": "15:00",
            **c,
        }))),
    ]


def test_placement_refusals_store_nothing(town):
    unavailable = town.teacher(
        "Part Time",
        ["violin"],
        [{"building_id": town.main["id"], "weekday": MONDAY, "from": "16:00", "to": "18:00"}],
    )
    gone = town.teacher("Gone", ["violin"], active=False)
    flautist = town.teacher("Flute Only", ["flute"])
    drummer = town.teacher("Drummer", ["drums", "violin"])
    small = town.room(town.main, "Komora", capacity=1)
    for name, place in placements(town):
        refused(place(teacher_id=unavailable), 422, "outside_availability")
        refused(place(start="19:30"), 422, "outside_hours")
        refused(place(teacher_id=gone), 422, "teacher_not_suitable")
        if name == "group":
            refused(place(room_id=small), 422, "room_not_suitable")
        else:
            refused(place(teacher_id=flautist), 422, "teacher_not_suitable")
        refused(place(teacher_id=str(uuid.uuid4())), 404, "teacher_not_found")
        refused(place(room_id=str(uuid.uuid4())), 404, "room_not_found")
    drums = town.applicant(3, instrument="drums")
    refused(town.trial(drums, teacher_id=drummer), 422, "room_not_suitable")
    refused(
        town.offer(drums, course_id=town.course("drums"), teacher_id=drummer),
        422,
        "room_not_suitable",
    )
    assert [a["status"] for a in town.applications()] == ["new"] * 3
    assert [a["trial"] or a["offer"] for a in town.applications()] == [None] * 3
    assert town.get("/groups").json() == []
    assert town.events("school.trial_invited") == town.events("school.place_offered") == []


def test_opening_hours_that_shrank_are_checked_again(town):
    town.put(
        f"/buildings/{town.main['id']}",
        {"name": "Hlavní budova", "hours": [{"weekday": 0, "opens": "16:00", "closes": "20:00"}]},
    )
    refused(town.offer(town.applicant(1)), 422, "outside_hours")


def test_a_group_without_a_size_limit_suits_no_room(town):
    theory = next(c["id"] for c in town.courses("group") if c["name_cs"] == "Hudební teorie 1")
    refused(town.post("/groups", town.group_body(course_id=theory)), 422, "room_not_suitable")


def test_busy_teacher_room_and_student(town):
    first, second = town.applicant(1), town.applicant(2)
    created(town.offer(first))
    refused(town.offer(second, room_id=town.piano_room), 409, "teacher_busy")
    refused(town.offer(second, teacher_id=town.jana), 409, "room_busy")
    refused(town.trial(second, room_id=town.piano_room), 409, "teacher_busy")
    refused(town.trial(second, teacher_id=town.jana), 409, "room_busy")
    refused(
        town.post(
            "/groups", town.group_body(teacher_id=town.petr, weekday=MONDAY, start="15:30")
        ),
        409,
        "teacher_busy",
    )
    # The same child again, with another teacher in another room.
    again = created(town.apply(email="family1@home.test", student_name="Dítě 1",
                               instrument="piano"))
    assert again == {"status": "received"}
    piano = town.applications()[-1]
    elsewhere = {"teacher_id": town.jana, "room_id": town.piano_room}
    refused(town.offer(piano, course_id=town.course("piano"), **elsewhere), 409, "student_busy")
    refused(town.trial(piano, **elsewhere), 409, "student_busy")
    # Touching times are free.
    created(town.offer(second, start="15:45"))


def test_a_move_between_buildings_takes_thirty_minutes(town):
    first, second = town.applicant(1), town.applicant(2)
    created(town.offer(first))  # Petr, main building, 15:00-15:45
    garden = {"room_id": town.garden_room}
    refused(town.offer(second, start="16:14", **garden), 409, "teacher_busy")
    refused(town.trial(second, start="13:46", **garden), 409, "teacher_busy")
    created(town.offer(second, start="16:15", **garden))
    # The student too, even with another teacher.
    town.apply(email="family1@home.test", student_name="Dítě 1", instrument="piano")
    piano = town.applications()[-1]
    away = {"course_id": town.course("piano"), "teacher_id": town.jana, **garden}
    refused(town.offer(piano, start="13:46", **away), 409, "student_busy")
    created(town.offer(piano, start="13:45", **away))


def test_an_offer_holds_every_lesson_date_to_the_end_of_term(town):
    first, second = town.applicant(1), town.applicant(2)
    created(town.offer(first, start_date="2026-10-01"))
    # A single date months later is taken ...
    refused(town.trial(second, date="2027-01-25"), 409, "teacher_busy")
    refused(town.trial(second, date="2026-10-05"), 409, "teacher_busy")
    # ... but not before the start date, and not in the next term.
    created(town.trial(second, date="2026-09-21"))
    created(town.trial(second, date="2027-02-08"))
    refused(town.offer(second, start_date="2026-09-07"), 409, "teacher_busy")


def test_one_later_trial_is_enough_to_refuse_a_weekly_time(town):
    first, second = town.applicant(1), town.applicant(2)
    created(town.trial(first, date="2027-01-25"))
    refused(town.offer(second), 409, "teacher_busy")
    refused(
        town.post("/groups", town.group_body(teacher_id=town.petr, weekday=MONDAY, start="15:00")),
        409,
        "teacher_busy",
    )
    created(town.offer(second, weekday=WEDNESDAY, start_date="2026-09-09"))


# --- offers ------------------------------------------------------------------------------


def test_an_individual_offer(town):
    application = town.applicant(1, language="en")
    shown = created(town.offer(application))
    assert shown["status"] == "offered"
    offer = shown["offer"]
    assert (offer["status"], offer["weekday"], offer["start"], offer["start_date"]) == (
        "open",
        MONDAY,
        "15:00",
        "2026-09-07",
    )
    assert offer["course"]["id"] == town.course() and offer["minutes"] == 45
    assert town.events("school.place_offered") == [
        {
            "offer_id": offer["id"],
            "family_id": application["family"]["id"],
            "student_name": "Dítě 1",
            "course_name": "Violin 45 min",
            "teacher_name": "Petr Dvořák",
            "weekday": 0,
            "time": "15:00",
            "start_date": "2026-09-07",
            "room": "Malá",
            "building": "Hlavní budova",
        }
    ]
    refused(town.offer(application, start="17:00"), 409, "application_state")
    refused(town.trial(application, start="17:00"), 409, "application_state")


def test_offer_refusals(town):
    application = town.applicant(1)
    refused(town.offer(application, start_date="2026-08-19"), 422, "start_date_invalid")
    refused(town.offer(application, start_date="2027-07-01"), 422, "start_date_invalid")
    # The last Monday is gone: Tuesday 30 June has no Monday left.
    refused(town.offer(application, start_date="2027-06-29"), 422, "start_date_invalid")
    refused(town.offer(application, course_id=town.course("piano")), 422, "course_mismatch")
    refused(town.offer(application, course_id=town.songbirds), 422, "course_mismatch")
    refused(town.offer(application, course_id=str(uuid.uuid4())), 404, "course_not_found")
    refused(
        town.post(f"/applications/{application['id']}/offer", {"start_date": "2026-09-07"}),
        422,
        "invalid_request",
    )
    refused(town.offer(application, group_id=str(uuid.uuid4())), 422, "invalid_request")
    refused(town.group_offer(application, {"id": str(uuid.uuid4())}), 404, "group_not_found")
    refused(town.group_offer(application, town.group()), 422, "course_mismatch")
    assert status(town, application) == "new" and town.events("school.place_offered") == []


def test_a_group_offer(town):
    group = town.group()
    assert (group["size_limit"], group["taken"], group["free"], group["minutes"]) == (2, 0, 2, 45)
    one, two, three = (town.songbird(n) for n in (1, 2, 3))
    shown = created(town.group_offer(one, group))
    assert (shown["status"], shown["offer"]["group_id"], shown["offer"]["start"]) == (
        "offered",
        group["id"],
        "16:00",
    )
    created(town.group_offer(two, group))  # members share teacher and room
    refused(town.group_offer(three, group), 409, "group_full")
    [listed] = town.get("/groups").json()
    assert (listed["taken"], listed["free"]) == (2, 0)
    created(town.answer(one, "accept"), 200)
    refused(town.group_offer(three, group), 409, "group_full")  # enrolment still counts
    # A violin application is not for this course.
    refused(town.group_offer(town.applicant(4), group), 422, "course_mismatch")
    assert town.events("school.place_offered")[0]["course_name"] == "Zpěváčci"


def test_group_offer_age_and_term(town):
    group = town.group()
    # 4 to 6 on the start date.
    young = town.songbird(1, birth_date="2022-09-09")
    old = town.songbird(2, birth_date="2019-09-08")
    refused(town.group_offer(young, group), 422, "age_not_allowed")
    refused(town.group_offer(old, group), 422, "age_not_allowed")
    created(town.group_offer(young, group, "2026-09-15"))
    refused(town.group_offer(old, group, "2027-02-01"), 422, "start_date_invalid")
    refused(town.group_offer(old, group, "2026-08-01"), 422, "start_date_invalid")


def test_a_trial_joins_a_group_and_the_student_is_there_once(town):
    group = town.group()
    one, two, three = (town.songbird(n) for n in (1, 2, 3))
    slot = {
        "date": "2026-09-08",
        "start": "16:00",
        "teacher_id": town.jana,
        "room_id": town.hall,
    }
    created(town.trial(one, **slot))
    created(town.trial(two, **slot))
    # Not exactly the group's time: an ordinary clash.
    refused(town.trial(three, **{**slot, "start": "16:15"}), 409, "teacher_busy")
    refused(town.trial(three, **{**slot, "minutes": 30}), 409, "teacher_busy")
    refused(town.trial(town.applicant(4), **slot), 409, "teacher_busy")  # another course
    # The trial is that child's lesson that day: no second place in the same hour.
    refused(town.group_offer(one, group), 409, "student_busy")
    created(town.group_offer(one, group, "2026-09-15"))


def test_an_enrolled_member_cannot_be_offered_the_same_group_again(town):
    group = town.group()
    one = town.songbird(1)
    created(town.group_offer(one, group))
    town.apply(email="family1@home.test", student_name="Dítě 1", instrument=None,
               course_id=town.songbirds)
    refused(town.group_offer(town.applications()[-1], group), 409, "student_busy")


# --- group slots -------------------------------------------------------------------------


def test_a_group_slot_holds_teacher_and_room_for_the_term(town):
    group = town.group()
    application = town.applicant(1)
    tuesday = {"weekday": TUESDAY, "start": "16:00", "start_date": "2027-01-26"}
    refused(town.offer(application, teacher_id=town.jana, **tuesday), 409, "teacher_busy")
    refused(town.offer(application, room_id=town.hall, **tuesday), 409, "room_busy")
    refused(town.post("/groups", town.group_body()), 409, "teacher_busy")
    created(town.offer(application, teacher_id=town.jana, weekday=TUESDAY, start="16:00",
                       start_date="2027-02-02"))
    assert town.delete(f"/groups/{group['id']}").status_code == 204
    assert town.get("/groups").json() == []
    refused(town.delete(f"/groups/{group['id']}"), 404, "group_not_found")


def test_group_slot_refusals(town):
    refused(town.post("/groups", town.group_body(course_id=town.course())), 404, "course_not_found")
    refused(
        town.post("/groups", town.group_body(term_id=str(uuid.uuid4()))), 404, "term_not_found"
    )


def test_a_group_with_any_offer_stays(town):
    group = town.group()
    one = town.songbird(1)
    created(town.group_offer(one, group))
    refused(town.delete(f"/groups/{group['id']}"), 409, "group_in_use")
    created(town.answer(one, "decline"), 200)
    refused(town.delete(f"/groups/{group['id']}"), 409, "group_in_use")


# --- at the same moment ------------------------------------------------------------------


def together(*calls):
    barrier = threading.Barrier(len(calls))
    results = [None] * len(calls)

    def run(index, call):
        barrier.wait()
        results[index] = call()

    threads = [threading.Thread(target=run, args=item) for item in enumerate(calls)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return results


def outcomes(results) -> list:
    return sorted((r.status_code, r.json().get("code", "")) for r in results)


def test_concurrent_offers_of_one_time_book_it_once(town):
    applications = [town.applicant(n) for n in range(1, 7)]
    body = town.offer_body()
    results = together(
        *[
            lambda a=a: town.post(f"/applications/{a['id']}/offer", body)
            for a in applications
        ]
    )
    assert outcomes(results) == [(201, "")] + [(409, "teacher_busy")] * 5
    assert len(town.events("school.place_offered")) == 1


def test_concurrent_offers_do_not_overfill_a_group(town):
    group = town.group()
    applications = [town.songbird(n) for n in range(1, 7)]
    results = together(*[lambda a=a: town.group_offer(a, group) for a in applications])
    assert outcomes(results) == [(201, "")] * 2 + [(409, "group_full")] * 4
