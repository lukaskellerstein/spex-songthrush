"""Audit findings 9, 10, 12, 13, 20 and 26: edits of what is booked, re-enrolment,
concerts, trial seats and overlapping breaks."""

from .conftest import MONDAY, TUESDAY, at, created, hours_body, refused
from .test_concerts import DAY, body as concert_body, of_day, plan
from .test_reenrolment import DEADLINE, answer as reanswer, open_round, rows

# --- finding 9: edits of rooms, hours and courses ----------------------------------------


def blocked(response) -> dict:
    refused(response, 409, "change_blocked")
    return response.json()["params"]


def room_body(name, capacity=3, **equipment) -> dict:
    return {"name": name, "capacity": capacity, "piano": False, "grand_piano": False,
            "drum_kit": False, "hall": False, **equipment}


def test_finding_9_the_drum_kit_stays_while_drum_lessons_are_booked(town):
    drummer = town.teacher("Bubeník", ["drums"])
    town.enrol_application = town.applicant(1, instrument="drums")
    application = town.enrol_application
    created(town.offer(application, course_id=town.course("drums"), teacher_id=drummer,
                       room_id=town.drum_room))
    created(town.answer(application, "accept"), 200)
    params = blocked(town.put(f"/rooms/{town.drum_room}", room_body("Bicí")))
    assert params["total"] == 20 and len(params["lessons"]) == 20
    first = params["lessons"][0]
    assert (first["kind"], first["date"], first["start"], first["teacher"], first["room"]) == (
        "lesson", "2026-09-07", "15:00", "Bubeník", "Bicí",
    )
    # Nothing changed; an edit that breaks nothing goes through.
    created(town.put(f"/rooms/{town.drum_room}", room_body("Bicí 2", drum_kit=True)), 200)


def test_finding_9_opening_hours_keep_booked_lessons_inside(town):
    town.enrol()
    week = [hours_body(day, "16:00", "20:00") for day in range(5)]
    url = f"/buildings/{town.main['id']}"
    assert blocked(town.put(url, {"name": "Hlavní budova", "hours": week}))["total"] == 20
    wider = [hours_body(day, "12:00", "20:00") for day in range(5)]
    created(town.put(url, {"name": "Hlavní budova", "hours": wider}), 200)


def test_finding_9_a_group_keeps_its_seats_length_and_room(town):
    group = town.group()
    town.member(1, group)
    town.member(2, group)
    course = next(c for c in town.courses("group") if c["id"] == town.songbirds)
    keys = ("name_cs", "name_en", "minutes", "size_limit", "min_age", "max_age")
    now = {k: course[k] for k in keys}
    url = f"/courses/{town.songbirds}"
    blocked(town.put(url, {**now, "size_limit": 1}))
    blocked(town.put(url, {**now, "size_limit": 25}))  # more than the hall holds
    blocked(town.put(url, {**now, "minutes": 60}))
    created(town.put(url, {**now, "size_limit": 5}), 200)
    blocked(town.put(f"/rooms/{town.hall}", room_body("Sál", capacity=4, hall=True,
                                                      grand_piano=True)))


def test_finding_9_a_trial_and_a_concert_hall_are_kept_too(town):
    created(town.trial(town.applicant(1, instrument="piano"), room_id=town.piano_room))
    assert blocked(town.put(f"/rooms/{town.piano_room}", room_body("Klavírní")))["lessons"][0][
        "kind"
    ] == "trial"


def test_finding_9_what_has_passed_does_not_block(town):
    town.enrol()
    at("2027-02-01")
    created(town.put(f"/buildings/{town.main['id']}",
                     {"name": "Hlavní budova", "hours": []}), 200)


# --- finding 26: overlapping breaks ------------------------------------------------------


def test_finding_26_overlapping_breaks_are_refused(town):
    url = f"/years/{town.year_id}/breaks"
    # The town has 29.-30.10.
    for start, end in [("2026-10-30", "2026-11-02"), ("2026-10-26", "2026-10-29"),
                       ("2026-10-01", "2026-11-30")]:
        refused(town.post(url, {"name": "Volno", "start": start, "end": end}), 409,
                "break_overlap")
    created(town.post(url, {"name": "Volno", "start": "2026-10-31", "end": "2026-11-02"}))


# --- finding 20: a trial into a full group -----------------------------------------------


def test_finding_20_a_trial_needs_a_free_seat_in_the_group(town):
    group = town.group()  # songbirds: two seats
    town.member(1, group)
    seat = dict(date="2026-09-08", start="16:00", teacher_id=town.jana, room_id=town.hall)
    first, second = town.songbird(2), town.songbird(3)
    created(town.trial(first, **seat))
    refused(town.trial(second, **seat), 409, "group_full")
    created(town.trial(first, **seat))  # its own earlier invitation does not count
    created(town.trial(second, **{**seat, "date": "2026-09-15"}))


def test_finding_20_the_room_capacity_counts_too(town):
    group = town.group(room_id=town.garden_room)
    town.member(1, group)
    town.member(2, group)
    seat = dict(date="2026-09-08", start="16:00", teacher_id=town.jana, room_id=town.garden_room)
    refused(town.trial(town.songbird(3), **seat), 409, "group_full")


# --- finding 10: re-enrolment ------------------------------------------------------------


def singers(town):
    """A child of 7 at the next term's start in a group for 4 to 6, and one of 5."""
    group = town.group()
    old = town.songbird(1, birth_date="2020-01-01")
    created(town.group_offer(old, group))
    created(town.answer(old, "accept"), 200)
    young = town.member(2, group)
    return town.enrolled(old), young


def test_finding_10_a_child_too_old_next_term_cannot_confirm(town):
    old, young = singers(town)
    at("2027-01-05")
    created(open_round(town), 200)
    problems = {r["enrolment_id"]: r["problem"] for r in rows(town)}
    assert problems == {old["enrolment"]: "age_not_allowed", young["enrolment"]: None}
    refused(reanswer(town, old, "confirm"), 422, "age_not_allowed")
    refused(town.post(f"/reenrolments/{old['enrolment']}/confirm"), 422, "age_not_allowed")
    created(reanswer(town, young, "confirm"), 200)


def test_finding_10_the_office_writes_to_the_families_with_a_place(town):
    old, young = singers(town)
    at("2027-01-05")
    url = f"/reenrolments/{town.term2['id']}"
    refused(town.post(url + "/notify"), 409, "no_recipients")  # no round yet
    assert created(open_round(town), 200)["notified_at"] is None
    assert created(town.post(url + "/notify"), 200) == {"families": 1}
    [told] = town.events("school.reenrolment_opened")
    assert told["deadline"] == DEADLINE
    assert [f["family_id"] for f in told["families"]] == [young["family"]]
    assert created(town.get(url), 200)["notified_at"] is not None
    created(reanswer(town, young, "confirm"), 200)
    refused(town.post(url + "/notify"), 409, "no_recipients")


# --- findings 12 and 13: concerts --------------------------------------------------------


def performer(town) -> tuple[dict, dict]:
    """A performs with Petr; A also has violin with Jana at the time of the concert."""
    who = town.enrol(1, start="18:00", teacher_id=town.jana, room_id=town.piano_room)
    other = town.enrol(2, start="13:00")
    return who, other


def program(town, who, other=None, **changes) -> dict:
    items = [{"student_id": who["student"], "piece": "Menuet", "teacher_id": town.petr}]
    return concert_body(town, who, items=items, **changes)


def test_finding_12_a_performers_lesson_with_another_teacher_is_cancelled(town):
    who, _ = performer(town)
    seen = created(town.post("/concerts/preview", program(town, who)), 200)
    assert [row["teacher_id"] for row in seen["lessons"]] == [town.jana]
    plan(town, who)
    assert of_day(town)[who["student"]]["cancelled_by"] == "school"


def test_finding_12_a_group_lesson_with_a_performer_is_cancelled_whole(town):
    group = town.group(weekday=MONDAY, start="18:00", room_id=town.garden_room)
    who = town.member(1, group, start_date=DAY)
    town.member(2, group, start_date=DAY)
    seen = created(town.post("/concerts/preview", program(town, who)), 200)
    assert [len(row["students"]) for row in seen["lessons"]] == [2]


def test_finding_12_a_started_lesson_or_a_trial_of_a_performer_refuses(town):
    who = town.enrol(1, start="17:00", teacher_id=town.jana, room_id=town.piano_room)
    at(DAY, "17:15")
    refused(town.post("/concerts/preview", program(town, who, start="17:30")), 409,
            "lesson_started")
    at("2026-09-01")
    application = town.applicant(3)
    created(town.trial(application, date="2026-09-14", start="18:30", teacher_id=town.jana,
                       room_id=town.piano_room))
    guest = {"id": application["student"]["id"]}
    items = [{"student_id": guest["id"], "piece": "Menuet", "teacher_id": town.petr}]
    body = concert_body(town, who, date="2026-09-14", items=items)
    refused(town.post("/concerts/preview", body), 409, "student_busy")


def test_finding_12_lessons_made_later_for_a_performer_are_cancelled(town):
    application = town.applicant(1)
    created(town.offer(application, start="18:00", teacher_id=town.jana,
                       room_id=town.piano_room))
    guest = {"student": application["student"]["id"]}
    plan(town, guest)
    created(town.answer(application, "accept"), 200)
    assert of_day(town)[guest["student"]]["cancelled_by"] == "school"


def program_items(town, *students, piece="Menuet") -> list[dict]:
    return [{"student_id": s["student"], "piece": piece, "teacher_id": town.petr}
            for s in students]


def test_finding_13_a_program_is_edited_with_the_same_checks(town):
    who, other = performer(town)
    concert = plan(town, other, start="19:30", minutes=30)
    assert concert["cancelled_lessons"] == []
    assert concert["items"][0]["student_id"] == other["student"]
    assert concert["items"][0]["teacher_id"] == town.petr
    url = f"/concerts/{concert['id']}"
    items = program_items(town, other, piece="Gavota")
    edited = created(town.put(url, {"title": "Jarní", "items": items,
                                    "cancel_lesson_ids": []}), 200)
    assert (edited["title"], [i["piece"] for i in edited["items"]]) == ("Jarní", ["Gavota"])

    concert = plan(town, other, date="2026-09-14", start="18:00", minutes=60)
    url = f"/concerts/{concert['id']}"
    items = program_items(town, other, who)
    seen = created(town.post(url + "/preview", {"items": items}), 200)
    assert [row["teacher_id"] for row in seen["lessons"]] == [town.jana]
    refused(town.put(url, {"title": "Jarní", "items": items, "cancel_lesson_ids": []}), 409,
            "concert_changed")
    ids = [row["id"] for row in seen["lessons"]]
    edited = created(town.put(url, {"title": "Jarní", "items": items,
                                    "cancel_lesson_ids": ids}), 200)
    assert [row["id"] for row in edited["cancelled_lessons"]] == ids
    # Taking the performer out again restores nothing.
    created(town.put(url, {"title": "Jarní", "items": program_items(town, other),
                           "cancel_lesson_ids": []}), 200)
    assert of_day(town, "2026-09-14")[who["student"]]["status"] == "cancelled"


def test_finding_13_a_cancelled_or_begun_concert_is_not_edited(town):
    who, other = performer(town)
    concert = plan(town, other, start="19:30", minutes=30)
    url = f"/concerts/{concert['id']}"
    change = {"title": "Jarní", "items": program_items(town, other), "cancel_lesson_ids": []}
    at(DAY, "19:45")
    refused(town.put(url, change), 422, "date_in_past")
    at("2026-09-01")
    created(town.post(url + "/cancel"), 200)
    refused(town.put(url, change), 409, "concert_cancelled")
    refused(town.put("/concerts/00000000-0000-0000-0000-000000000000", change), 404,
            "concert_not_found")
