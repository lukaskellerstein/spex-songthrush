"""Teacher profiles from identity's events, instruments and availability."""

import uuid

from app.handlers import SUBSCRIPTIONS
from .conftest import hours_body, refused


def listed(school) -> list[dict]:
    return school.get("/teachers").json()


def test_school_listens_to_accounts():
    assert [s.event_type for s in SUBSCRIPTIONS] == [
        "identity.account_changed",
        "billing.family_block_changed",
    ]


def test_a_teacher_account_becomes_a_profile(school):
    teacher_id = school.teacher_event()
    assert listed(school) == [
        {
            "id": teacher_id,
            "name": "Petr Dvořák",
            "email": "petr@school.test",
            "active": True,
            "instruments": [],
            "availability": [],
        }
    ]
    assert school.get("/teachers/me", role="teacher", user_id=teacher_id).json() == listed(school)[0]


def test_newer_versions_win(school):
    teacher_id = school.teacher_event(version=2)
    school.put(f"/teachers/{teacher_id}/instruments", {"instruments": ["violin"]})
    event_id = uuid.uuid4()
    school.teacher_event(teacher_id, version=3, event_id=event_id, active=False, name="Petr D.")
    school.teacher_event(teacher_id, version=3, name="Repeated version")
    school.teacher_event(teacher_id, version=1, name="Older")
    school.teacher_event(teacher_id, version=9, event_id=event_id, name="Same event again")
    [teacher] = listed(school)
    assert (teacher["name"], teacher["active"], teacher["instruments"]) == (
        "Petr D.",
        False,
        ["violin"],
    )


def test_other_roles_are_ignored(school):
    for role in ("office", "director", "parent"):
        school.teacher_event(role=role)
    assert listed(school) == []


def test_the_office_sets_instruments(school):
    teacher_id = school.teacher_event()
    path = f"/teachers/{teacher_id}/instruments"
    saved = school.put(path, {"instruments": ["drums", "piano", "drums"]})
    assert saved.json()["instruments"] == ["piano", "drums"]
    for role in ("teacher", "parent"):
        refused(
            school.put(path, {"instruments": []}, role=role, user_id=teacher_id), 403, "forbidden"
        )
    refused(school.put(path, {"instruments": ["harp"]}), 422, "invalid_request")
    refused(
        school.put(f"/teachers/{uuid.uuid4()}/instruments", {"instruments": []}),
        404,
        "teacher_not_found",
    )
    assert listed(school)[0]["instruments"] == ["piano", "drums"]
    assert school.put(path, {"instruments": []}, role="director").json()["instruments"] == []


def slot(building, weekday=0, start="13:00", end="15:00"):
    return {"building_id": building["id"], "weekday": weekday, "from": start, "to": end}


def saved_slots(school) -> list[tuple]:
    return [(s["weekday"], s["from"], s["to"]) for s in listed(school)[0]["availability"]]


def test_the_teacher_or_the_office_replaces_the_availability(school):
    building = school.building()
    garden = school.building("Zahradní dům", [hours_body(0, "14:00", "19:00")])
    teacher_id = school.teacher_event()
    path = f"/teachers/{teacher_id}/availability"
    own = school.put(
        path,
        {"availability": [slot(building, 1), slot(building), slot(garden, 0, "15:00", "19:00")]},
        role="teacher",
        user_id=teacher_id,
    )
    assert own.status_code == 200
    assert saved_slots(school) == [
        (0, "13:00", "15:00"),
        (0, "15:00", "19:00"),
        (1, "13:00", "15:00"),
    ]
    assert not any(s["outside_hours"] for s in own.json()["availability"])
    by_office = school.put(path, {"availability": [slot(building, 4, "18:00", "20:00")]})
    assert by_office.status_code == 200
    assert saved_slots(school) == [(4, "18:00", "20:00")]
    assert school.put(path, {"availability": []}, role="director").json()["availability"] == []


def test_bad_availability_changes_nothing(school):
    building = school.building()
    teacher_id = school.teacher_event()
    path = f"/teachers/{teacher_id}/availability"
    school.put(path, {"availability": [slot(building)]})
    for slots, code in (
        ([slot(building, start="12:00")], "availability_outside_hours"),
        ([slot(building, end="20:30")], "availability_outside_hours"),
        ([slot(building, weekday=5)], "availability_outside_hours"),
        ([slot(building), slot(building, start="14:00", end="16:00")], "availability_overlap"),
        ([slot(building, start="15:00", end="15:00")], "hours_invalid"),
        ([slot(building, start="16:00", end="15:00")], "hours_invalid"),
    ):
        refused(school.put(path, {"availability": slots}), 422, code)
    refused(
        school.put(path, {"availability": [slot({"id": str(uuid.uuid4())})]}),
        404,
        "building_not_found",
    )
    assert saved_slots(school) == [(0, "13:00", "15:00")]


def test_only_the_own_availability(school):
    building = school.building()
    teacher_id = school.teacher_event()
    other_id = school.teacher_event(email="eva@school.test", name="Eva")
    body = {"availability": [slot(building)]}
    for target in (teacher_id, str(uuid.uuid4())):
        refused(
            school.put(
                f"/teachers/{target}/availability", body, role="teacher", user_id=other_id
            ),
            403,
            "forbidden",
        )
    refused(
        school.put(f"/teachers/{teacher_id}/availability", body, role="parent"), 403, "forbidden"
    )
    assert all(t["availability"] == [] for t in listed(school))


def test_no_profile(school):
    stranger = str(uuid.uuid4())
    refused(school.get("/teachers/me", role="teacher", user_id=stranger), 404, "teacher_not_found")
    refused(
        school.put(
            f"/teachers/{stranger}/availability",
            {"availability": []},
            role="teacher",
            user_id=stranger,
        ),
        404,
        "teacher_not_found",
    )
    refused(
        school.put(f"/teachers/{stranger}/availability", {"availability": []}),
        404,
        "teacher_not_found",
    )


def test_shrunk_opening_hours_keep_and_mark_availability(school):
    building = school.building()
    teacher_id = school.teacher_event()
    path = f"/teachers/{teacher_id}/availability"
    body = {"availability": [slot(building), slot(building, 1, "16:00", "18:00")]}
    school.put(path, body)
    school.put(
        f"/buildings/{building['id']}",
        {"name": building["name"], "hours": [hours_body(1, "16:00", "20:00")]},
    )
    assert [s["outside_hours"] for s in listed(school)[0]["availability"]] == [True, False]
    refused(school.put(path, body), 422, "availability_outside_hours")
    assert len(listed(school)[0]["availability"]) == 2
