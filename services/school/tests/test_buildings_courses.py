"""Buildings, opening hours, rooms and the course catalogue."""

import uuid

from .conftest import hours_body, refused


def room_body(name="Učebna 1", capacity=2, **equipment):
    return {
        "name": name,
        "capacity": capacity,
        "piano": False,
        "grand_piano": False,
        "drum_kit": False,
        "hall": False,
        **equipment,
    }


def test_buildings_and_rooms_are_saved_and_editable(school):
    building = school.building(
        hours=[hours_body(5, "09:00", "13:00"), hours_body(0, "13:00", "20:00")]
    )
    assert building["hours"] == [
        hours_body(0, "13:00", "20:00"),
        hours_body(5, "09:00", "13:00"),
    ]
    rooms = f"/buildings/{building['id']}/rooms"
    hall = school.post(rooms, room_body("Sál", 20, grand_piano=True, hall=True))
    assert hall.status_code == 201
    assert hall.json()["grand_piano"] and hall.json()["hall"] and not hall.json()["drum_kit"]

    changed = school.put(f"/rooms/{hall.json()['id']}", room_body("Velký sál", 25, drum_kit=True))
    assert changed.status_code == 200
    [listed] = school.get("/buildings").json()[0]["rooms"]
    assert (listed["name"], listed["capacity"], listed["drum_kit"], listed["hall"]) == (
        "Velký sál",
        25,
        True,
        False,
    )

    renamed = school.put(
        f"/buildings/{building['id']}",
        {"name": "Hlavní", "hours": [hours_body(0, "14:00", "19:00")]},
    )
    assert renamed.json()["hours"] == [hours_body(0, "14:00", "19:00")]
    assert [b["name"] for b in school.get("/buildings", role="teacher").json()] == ["Hlavní"]


def test_bad_hours(school):
    building = school.building()
    path = f"/buildings/{building['id']}"
    for hours in (
        [hours_body(0, "13:00", "13:00")],
        [hours_body(0, "14:00", "13:00")],
        [hours_body(0, "09:00", "10:00"), hours_body(0, "13:00", "14:00")],
        [hours_body(day % 7, "09:00", "10:00") for day in range(8)],
    ):
        refused(school.put(path, {"name": "x", "hours": hours}), 422, "hours_invalid")
    for hours in ([hours_body(7, "09:00", "10:00")], [hours_body(0, "09:00:30", "10:00")],
                  [hours_body(0, "09:00Z", "10:00")]):  # fmt: skip
        refused(school.put(path, {"name": "x", "hours": hours}), 422, "invalid_request")
    assert school.get("/buildings").json() == [building]


def test_names_are_unique(school):
    first = school.building("Hlavní budova")
    second = school.building("Zahradní dům")
    refused(school.post("/buildings", {"name": " Hlavní budova "}), 409, "name_taken")
    refused(
        school.put(f"/buildings/{second['id']}", {"name": "Hlavní budova", "hours": []}),
        409,
        "name_taken",
    )
    rooms = f"/buildings/{first['id']}/rooms"
    assert school.post(rooms, room_body("1")).status_code == 201
    other = school.post(rooms, room_body("2")).json()
    refused(school.post(rooms, room_body("1")), 409, "name_taken")
    refused(school.put(f"/rooms/{other['id']}", room_body("1")), 409, "name_taken")
    # The same room name in the other building is fine.
    assert school.post(f"/buildings/{second['id']}/rooms", room_body("1")).status_code == 201


def test_bad_rooms_and_unknown_things(school):
    building = school.building()
    rooms = f"/buildings/{building['id']}/rooms"
    refused(school.post(rooms, room_body(capacity=0)), 422, "invalid_request")
    refused(school.post(rooms, room_body(name="")), 422, "invalid_request")
    unknown = uuid.uuid4()
    refused(school.post(f"/buildings/{unknown}/rooms", room_body()), 404, "building_not_found")
    refused(
        school.put(f"/buildings/{unknown}", {"name": "x", "hours": []}), 404, "building_not_found"
    )
    refused(school.put(f"/rooms/{unknown}", room_body()), 404, "room_not_found")


def test_the_catalogue(school):
    individual = school.courses("individual")
    assert len(individual) == 21
    assert {(c["instrument"], c["minutes"]) for c in individual} == {
        (instrument, minutes)
        for instrument in "piano violin cello guitar flute drums singing".split()
        for minutes in (30, 45, 60)
    }
    groups = school.courses("group")
    assert [(c["name_en"], c["minutes"], c["min_age"], c["max_age"]) for c in groups] == [
        ("Music theory 1", 45, None, None),
        ("Music theory 2", 45, None, None),
        ("Music theory 3", 45, None, None),
        ("Music theory 4", 45, None, None),
        ("Little Songbirds", 45, 4, 6),
        ("Ensemble 1", 60, None, None),
        ("Ensemble 2", 60, None, None),
    ]
    assert all(c["size_limit"] is None and c["name_cs"] for c in groups)


def group_body(**changes):
    return {
        "name_cs": "Orchestr",
        "name_en": "Orchestra",
        "minutes": 90,
        "size_limit": 12,
        "min_age": 8,
        "max_age": 15,
        **changes,
    }


def test_the_office_changes_a_group_course(school):
    course = school.courses("group")[-1]
    changed = school.put(f"/courses/{course['id']}", group_body())
    assert changed.status_code == 200
    assert school.courses("group")[-1] == {**course, **group_body()}
    unset = school.put(
        f"/courses/{course['id']}", group_body(size_limit=None, min_age=None, max_age=None)
    )
    assert unset.json()["size_limit"] is None


def test_bad_course_changes(school):
    group = school.courses("group")[0]
    individual = school.courses("individual")[0]
    path = f"/courses/{group['id']}"
    refused(school.put(path, group_body(min_age=16)), 422, "course_invalid")
    refused(school.put(path, group_body(size_limit=0)), 422, "invalid_request")
    refused(school.put(path, group_body(minutes=0)), 422, "invalid_request")
    refused(school.put(f"/courses/{individual['id']}", group_body()), 404, "course_not_found")
    refused(school.put(f"/courses/{uuid.uuid4()}", group_body()), 404, "course_not_found")
    assert school.courses("group")[0] == group
