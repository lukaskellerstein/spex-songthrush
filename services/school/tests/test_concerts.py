"""Concerts: what planning takes and cancels, what cancelling gives back, who sees them."""

import uuid

from app import concerts_api
from app.models import MakeupTime
from songthrush_common import testing

from .conftest import MONDAY, at, created, refused
from .test_access import concrete
from .test_joining_access import declared

DAY = "2026-09-07"  # a Monday
WEEK = "2026-09-14"


def evening(town) -> dict:
    """Four Monday lessons around an evening: A is Petr's at 18:00, B Jana's at 17:00 in
    another room, C Petr's in the other building ending 15 minutes before 17:00, and a
    group in the hall at 18:00."""
    town.prices()
    a = town.enrol(1, start="18:00")
    b = town.enrol(2, start="17:00", teacher_id=town.jana, room_id=town.piano_room)
    c = town.enrol(3, start="16:00", room_id=town.garden_room)
    group = town.group(weekday=MONDAY, start="18:00")
    member = town.member(4, group, start_date=DAY)
    return {"a": a, "b": b, "c": c, "group": member}


def body(town, who, **changes) -> dict:
    return {
        "date": DAY,
        "start": "17:00",
        "minutes": 120,
        "room_id": town.hall,
        "items": [{"student_id": who["student"], "piece": "Menuet", "teacher_id": town.petr}],
        **changes,
    }


def preview(town, who, **changes) -> dict:
    return created(town.post("/concerts/preview", body(town, who, **changes)), 200)


def plan(town, who, **changes) -> dict:
    seen = preview(town, who, **changes)
    return created(
        town.post(
            "/concerts",
            body(
                town,
                who,
                title="Zimní koncert",
                cancel_lesson_ids=[row["id"] for row in seen["lessons"]],
                **changes,
            ),
        )
    )


def of_day(town, day=DAY) -> dict[str, dict]:
    """The lessons of a day by student id."""
    return {
        row["students"][0]["student_id"]: row
        for row in town.lessons(**{"from": day, "to": day})
    }


def test_the_preview_names_what_would_go_and_writes_nothing(town):
    who = evening(town)
    offered = town.makeup_time(DAY, start="18:45")
    town.makeup_time(DAY, start="13:00")
    published = len(testing.published(town.db))
    seen = preview(town, who["a"])
    mine = of_day(town)
    assert {row["id"] for row in seen["lessons"]} == {
        mine[who[key]["student"]]["id"] for key in ("a", "c", "group")
    }
    assert [t["id"] for t in seen["makeup_times"]] == [offered["id"]]
    assert {row["status"] for row in mine.values()} == {"scheduled"}
    assert len(testing.published(town.db)) == published
    assert created(town.get("/concerts"), 200) == []


def test_planning_cancels_by_the_school_and_tells_the_families(town):
    who = evening(town)
    offered = town.makeup_time(DAY, start="18:45")
    concert = plan(town, who["a"])
    mine = of_day(town)
    states = {key: (mine[w["student"]]["status"], mine[w["student"]]["cancelled_by"])
              for key, w in who.items()}
    assert states == {
        "a": ("cancelled", "school"),
        "b": ("scheduled", None),
        "c": ("cancelled", "school"),
        "group": ("cancelled", "school"),
    }
    told = {
        ref["family_id"]
        for event in town.events("school.lesson_cancelled")
        for ref in event["families"]
    }
    assert told == {who[key]["family"] for key in ("a", "c", "group")}
    with town.db.session() as session:
        assert session.get(MakeupTime, uuid.UUID(offered["id"])).status == "withdrawn"
    assert len(concert["cancelled_lessons"]) == 3
    assert concert["items"][0]["photo_consent"] is False
    # The following week is untouched.
    assert {row["status"] for row in of_day(town, WEEK).values()} == {"scheduled"}


def test_nothing_is_written_when_the_lessons_changed_since_the_preview(town):
    who = evening(town)
    seen = preview(town, who["a"])
    stale = [row["id"] for row in seen["lessons"]][1:]
    refused(
        town.post("/concerts", body(town, who["a"], title="K", cancel_lesson_ids=stale)),
        409,
        "concert_changed",
    )
    assert created(town.get("/concerts"), 200) == []
    assert {row["status"] for row in of_day(town).values()} == {"scheduled"}


def test_the_hall_and_the_teachers_are_taken(town):
    who = evening(town)
    plan(town, who["a"])
    newcomer = town.applicant(9)
    refused(town.trial(newcomer, start="17:30", room_id=town.plain_room), 409, "teacher_busy")
    refused(
        town.trial(newcomer, start="17:45", teacher_id=town.jana, room_id=town.hall),
        409,
        "room_busy",
    )
    # The time to change buildings holds for a concert too.
    refused(
        town.trial(newcomer, start="16:00", room_id=town.garden_room), 409, "teacher_busy"
    )
    refused(
        town.post("/makeup-times", {"date": DAY, "start": "18:00", "minutes": 45,
                                    "teacher_id": town.petr, "room_id": town.plain_room}),
        409,
        "teacher_busy",
    )
    refused(town.post("/concerts/preview", body(town, who["a"], start="18:30")),
            409, "teacher_busy")
    # A cancelled lesson does not come back into the evening.
    at("2026-09-08", "10:00")
    lesson = of_day(town)[who["a"]["student"]]
    refused(town.mark(lesson), 409, "teacher_busy")


def test_a_weekly_place_made_later_loses_the_lesson_of_that_evening(town):
    who = evening(town)
    plan(town, who["a"])
    late = town.enrol(5, start="18:45")  # Petr, Mondays
    mine = of_day(town)[late["student"]]
    assert (mine["status"], mine["cancelled_by"]) == ("cancelled", "school")
    assert of_day(town, WEEK)[late["student"]]["status"] == "scheduled"
    [concert] = created(town.get("/concerts"), 200)
    assert mine["id"] in {row["id"] for row in concert["cancelled_lessons"]}


def test_every_group_member_who_comes_later_is_told_of_the_cancelled_evening(town):
    who = evening(town)
    group = town.group(weekday=MONDAY, start="18:45", teacher_id=town.petr,
                       room_id=town.plain_room)
    created(town.post(
        "/concerts",
        body(town, who["a"], title="K",
             cancel_lesson_ids=[r["id"] for r in preview(town, who["a"])["lessons"]]),
    ))
    first = town.member(6, group, start_date=DAY)
    second = town.member(7, group, start_date=DAY)
    [shared] = [row for row in town.lessons(**{"from": DAY, "to": DAY})
                if row["start"] == "18:45"]
    assert (shared["status"], len(shared["students"])) == ("cancelled", 2)
    told = [
        [ref["family_id"] for ref in event["families"]]
        for event in town.events("school.lesson_cancelled")
        if event["lesson_id"] == shared["id"]
    ]
    assert told == [[first["family"]], [second["family"]]]


def test_cancelling_releases_the_time_and_lessons_stay_cancelled(town):
    who = evening(town)
    concert = plan(town, who["a"])
    path = f"/concerts/{concert['id']}/cancel"
    cancelled = created(town.post(path), 200)
    assert cancelled["status"] == "cancelled"
    assert [row["id"] for row in cancelled["cancelled_lessons"]] == [
        row["id"] for row in concert["cancelled_lessons"]
    ]
    assert of_day(town)[who["a"]["student"]]["status"] == "cancelled"
    assert town.trial(town.applicant(9), start="18:00").status_code == 201
    refused(town.post(path), 409, "concert_cancelled")
    refused(town.post(f"/concerts/{uuid.uuid4()}/cancel"), 404, "concert_not_found")


def test_a_concert_that_has_begun_stays(town):
    who = evening(town)
    concert = plan(town, who["a"])
    at(DAY, "17:00")
    refused(town.post(f"/concerts/{concert['id']}/cancel"), 422, "date_in_past")


def test_what_cannot_be_planned(town):
    who = evening(town)

    def tried(status, code, **changes):
        refused(town.post("/concerts/preview", body(town, who["a"], **changes)), status, code)

    tried(404, "room_not_found", room_id=str(uuid.uuid4()))
    tried(422, "room_not_suitable", room_id=town.plain_room)
    tried(422, "date_in_past", date="2026-08-19")
    tried(422, "outside_hours", start="23:00")
    item = body(town, who["a"])["items"][0]
    tried(404, "student_not_found", items=[{**item, "student_id": str(uuid.uuid4())}])
    tried(404, "teacher_not_found", items=[{**item, "teacher_id": str(uuid.uuid4())}])
    tried(422, "invalid_request", items=[])
    created(town.trial(town.applicant(9), start="18:45", teacher_id=town.jana,
                       room_id=town.hall))
    tried(409, "room_busy")
    at(DAY, "17:00")
    tried(422, "date_in_past")


def test_a_family_that_left_does_not_perform(town):
    who = evening(town)
    created(town.post(f"/families/{who['a']['family']}/left"), 200)
    refused(town.post("/concerts/preview", body(town, who["a"])), 409, "family_left")


def test_a_started_lesson_refuses_the_concert(town):
    who = evening(town)
    at(DAY, "16:15")  # the lesson at 16:00 in the other building is running
    refused(town.post("/concerts/preview", body(town, who["a"])), 409, "lesson_started")


# --- who sees what -----------------------------------------------------------------------


def program(town, who) -> dict:
    items = [
        {"student_id": who["a"]["student"], "piece": "Menuet", "teacher_id": town.petr},
        {"student_id": who["b"]["student"], "piece": "Ukolébavka", "teacher_id": town.petr},
    ]
    return plan(town, who["a"], items=items)


def test_parents_of_performers_and_their_teachers_see_the_program(town):
    who = evening(town)
    concert = program(town, who)

    def family(key):
        path = "/family/concerts"
        return created(town.as_parent(who[key]["family"], "GET", path), 200)

    [mine] = family("a")
    assert [(i["student_name"], i["piece"], i["own"]) for i in mine["items"]] == [
        ("Dítě 1", "Menuet", True),
        ("Dítě 2", "Ukolébavka", False),
    ]
    assert "photo_consent" not in mine["items"][0] and "cancelled_lessons" not in mine
    assert family("c") == []
    [taught] = created(town.get("/concerts", role="teacher", user_id=town.petr), 200)
    assert [i["piece"] for i in taught["items"]] == ["Menuet", "Ukolébavka"]
    assert "photo_consent" not in taught["items"][0] and "cancelled_lessons" not in taught
    assert created(town.get("/concerts", role="teacher", user_id=town.jana), 200) == []
    created(town.post(f"/concerts/{concert['id']}/cancel"), 200)
    assert family("a")[0]["status"] == "cancelled"
    at(WEEK, "10:00")
    assert family("a") == []
    assert created(town.get("/concerts", role="teacher", user_id=town.petr), 200) == []


def test_the_options_for_planning(town):
    who = evening(town)
    options = created(town.get("/concerts/options"), 200)
    assert [h["id"] for h in options["halls"]] == [town.hall]
    assert {t["id"] for t in options["teachers"]} == {town.petr, town.jana}
    student = next(s for s in options["students"] if s["id"] == who["b"]["student"])
    assert student["teacher_ids"] == [town.jana]


PARENT = [("GET", "/family/concerts")]
OFFICE = [
    ("GET", "/concerts/options"),
    ("POST", "/concerts"),
    ("POST", "/concerts/preview"),
    ("POST", "/concerts/{concert_id}/cancel"),
    ("POST", "/concerts/{concert_id}/preview"),
    ("PUT", "/concerts/{concert_id}"),
]
STAFF = [("GET", "/concerts")]


def test_who_may_call(town):
    assert declared(concerts_api) == sorted(PARENT + OFFICE + STAFF)
    allowed = [
        (PARENT, {"parent"}),
        (OFFICE, {"office", "director"}),
        (STAFF, {"office", "director", "teacher"}),
    ]
    for routes, roles in allowed:
        for method, template in routes:
            path = concrete(template)
            refused(town.call(None, method, path), 401, "not_signed_in")
            for role in {"parent", "teacher", "office", "director"} - roles:
                refused(town.call(role, method, path), 403, "forbidden")
