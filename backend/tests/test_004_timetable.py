"""Spec 004 Timetable."""

from datetime import date, timedelta

import pytest

from songthrush import sample

# A school year far ahead, so that "today" is before it whenever the tests run.
YEAR = {
    "term1_start": "2030-09-02",
    "term1_end": "2031-01-31",
    "term2_start": "2031-02-03",
    "term2_end": "2031-06-30",
    "breaks": [{"name": "Podzimní", "start": "2030-10-28", "end": "2030-10-29"}],
}
MONDAY, TUESDAY = 0, 1


def at(world, service, signed_in):
    client = world.client(service)
    client.cookies.update(dict(signed_in.cookies))
    return client


class School:
    """Two buildings, their rooms, two teachers and three families."""

    def __init__(self, world):
        self.world = world
        director = world.director()
        world.staff(director, "teacher", "ucitel@example.com")
        world.staff(director, "teacher", "druhy@example.com")
        world.deliver("school")
        self.api = at(world, "school", director)
        hours = [{"weekday": d, "opens": "13:00", "closes": "20:00"} for d in (MONDAY, TUESDAY)]
        self.main = self.post("buildings", name="Hlavní", hours=hours)["id"]
        self.garden = self.post("buildings", name="Zahrada", hours=hours)["id"]
        self.piano_room = self.room(self.main, "Klavírní", piano=True, size=4)
        self.plain = self.room(self.main, "Obyčejná", size=2)
        self.drum_room = self.room(self.main, "Bicí", drum_room=True, size=3)
        self.far = self.room(self.garden, "Zahradní", piano=True, size=10)
        self.piano = self.post("instruments", name="Klavír", needs="piano")["id"]
        self.violin = self.post("instruments", name="Housle")["id"]
        self.drums = self.post("instruments", name="Bicí", needs="drums")["id"]
        self.group = self.post(
            "groups",
            name="Soubor",
            kind="ensemble",
            min_age=8,
            max_age=12,
            size_limit=3,
            length_minutes=60,
        )["id"]
        self.post("years", **YEAR)
        teachers = {t["email"]: t["id"] for t in self.api.get("/api/school/teachers").json()}
        self.teacher, self.other = teachers["ucitel@example.com"], teachers["druhy@example.com"]
        # The first teacher cannot teach before 14:00 or after 19:00.
        for teacher, start, end in (
            (self.teacher, "14:00", "19:00"),
            (self.other, "13:00", "20:00"),
        ):
            spans = [
                {"building_id": b, "weekday": d, "start": start, "end": end}
                for b in (self.main, self.garden)
                for d in (MONDAY, TUESDAY)
            ]
            url = f"/api/school/teachers/{teacher}/hours"
            assert self.api.put(url, json={"hours": spans}).status_code == 200
        # Born so that they are 9, 9, 9, 9 and 16 on the first day of the term.
        self.anna, self.ben = self.family("novak", "cs", ["2021-01-05", "2021-02-05"])
        self.cyril, self.dana = self.family("smith", "en", ["2021-03-05", "2021-04-05"])
        [self.old] = self.family("stary", "cs", ["2014-01-05"])

    def post(self, what, **data):
        response = self.api.post(f"/api/school/{what}", json=data)
        assert response.status_code == 201, response.text
        return response.json()

    def room(self, building, name, **data):
        return self.post(f"buildings/{building}/rooms", name=name, **data)["id"]

    def family(self, name, language, births):
        family = self.post(
            "families",
            email=f"{name}@example.com",
            name=f"Rodič {name}",
            phone=f"+420 000 {name}",
            language=language,
            students=[{"name": f"{name} {i}", "birth_date": b} for i, b in enumerate(births)],
        )
        return [s["id"] for s in family["students"]]

    def lesson(self, students=None, **changes):
        """A violin lesson on Monday at 15:00, unless changed."""
        if students is None:
            students = [self.anna]
        data = {
            "year": 2030,
            "term": 1,
            "weekday": MONDAY,
            "start": "15:00",
            "teacher_id": self.teacher,
            "room_id": self.plain,
            "instrument_id": self.violin,
            "length_minutes": 45,
            "students": [s if isinstance(s, dict) else {"student_id": s} for s in students],
        }
        data.update(changes)
        if data.get("group_id"):
            data["instrument_id"] = data["length_minutes"] = None
        return data

    def plan(self, students=None, **changes):
        return self.api.post("/api/school/timetable", json=self.lesson(students, **changes))

    def planned(self, students=None, **changes):
        response = self.plan(students, **changes)
        assert response.status_code == 201, response.text
        return response.json()

    def refused(self, rule, students=None, **changes):
        response = self.plan(students, **changes)
        assert response.status_code in (409, 422), (rule, response.text)
        assert response.json()["detail"] == rule

    def dates(self, lesson):
        response = self.api.get(f"/api/school/timetable/{lesson['id']}/lessons")
        assert response.status_code == 200, response.text
        return [date.fromisoformat(row["date"]) for row in response.json()]

    def sign_in_parent(self, email):
        world = self.world
        world.deliver("identity", source="school")
        client = world.client()
        assert client.post("/api/identity/parent-link", json={"email": email}).status_code == 202
        [event] = [e for e in world.deliver() if e.payload.get("to") == email]
        token = event.payload["body"].split("#token=")[1].split()[0]
        response = client.post("/api/identity/parent-link/redeem", json={"token": token})
        assert response.status_code == 200, response.text
        return at(world, "school", client)


@pytest.fixture
def school(world):
    return School(world)


def weekdays(first, last, weekday, without=()):
    day, days = date.fromisoformat(first), []
    while day <= date.fromisoformat(last):
        if day.weekday() == weekday and day.isoformat() not in without:
            days.append(day)
        day += timedelta(days=1)
    return days


def test_a1_a_weekly_lesson_is_inside_the_teachers_and_the_buildings_hours(school):
    made = school.planned()
    assert (made["weekday"], made["start"], made["end"]) == (MONDAY, "15:00", "15:45")
    assert (made["teacher_id"], made["room_id"]) == (school.teacher, school.plain)
    listed = school.api.get("/api/school/timetable?year=2030&term=1").json()
    assert listed == [made]

    for start in ("13:00", "18:30"):  # before and past the teacher's hours
        school.refused("outside_teacher_hours", [school.ben], start=start, weekday=TUESDAY)
    for start in ("12:00", "19:30"):  # the building is closed
        school.refused("outside_opening_hours", [school.ben], start=start, teacher_id=school.other)
    school.refused("outside_opening_hours", [school.ben], weekday=2)
    school.refused("invalid", [school.ben], length_minutes=40, weekday=TUESDAY)
    school.refused("invalid", [school.ben, school.cyril], weekday=TUESDAY)

    # A change passes the same rules; a refused change leaves the lesson as it was.
    url = f"/api/school/timetable/{made['id']}"
    assert school.api.put(url, json=school.lesson(start="13:00")).status_code == 422
    moved = school.api.put(url, json=school.lesson(start="16:00"))
    assert moved.status_code == 200, moved.text
    assert moved.json()["start"] == "16:00"
    assert school.api.delete(url).status_code == 204
    assert school.api.get("/api/school/timetable?year=2030&term=1").json() == []


def test_a2_rooms_fit_drums_pianos_and_groups(school):
    school.refused("needs_drum_room", instrument_id=school.drums)
    school.planned(instrument_id=school.drums, room_id=school.drum_room)
    school.refused("needs_piano", [school.ben], instrument_id=school.piano, weekday=TUESDAY)
    school.planned(
        [school.ben], instrument_id=school.piano, room_id=school.piano_room, weekday=TUESDAY
    )

    group = {"group_id": school.group, "room_id": school.far, "weekday": TUESDAY, "start": "17:00"}
    four = [school.anna, school.ben, school.cyril, school.dana]
    school.refused("group_full", four, **group)
    school.refused("wrong_age", [school.anna, school.old], **group)
    school.refused("room_too_small", four[:3], **{**group, "room_id": school.plain})
    made = school.planned(four[:3], **group)
    assert (made["end"], [s["student_id"] for s in made["students"]]) == ("18:00", four[:3])


def test_a3_nobody_is_in_two_places_and_travel_takes_30_minutes(school):
    school.planned()  # Monday 15:00-15:45, first teacher, plain room, Anna
    other = {"teacher_id": school.other, "room_id": school.piano_room}
    school.refused("teacher_busy", [school.ben], room_id=school.piano_room, start="15:30")
    school.refused("room_busy", [school.ben], teacher_id=school.other, start="14:30")
    school.refused("student_busy", [school.anna], start="15:15", **other)
    school.planned([school.ben], start="15:30", **other)  # nothing is shared
    school.planned([school.cyril], start="15:45")  # one ends as the next begins
    school.planned([school.dana], weekday=TUESDAY)  # another day
    school.planned(term=2)  # another term

    # The first teacher ends at 16:30 on Monday in the main building.
    garden = {"room_id": school.far}
    school.refused("travel_time", [school.dana], start="16:59", **garden)
    school.planned([school.dana], start="17:00", **garden)
    school.refused("travel_time", [school.old], weekday=TUESDAY, start="14:00", **garden)
    school.planned([school.old], weekday=TUESDAY, start="14:30", length_minutes=30)
    # Before a lesson too: Tuesday 15:00 is in the main building.
    school.refused("travel_time", [school.old], weekday=TUESDAY, start="16:14", **garden)


def test_a4_a_weekly_lesson_gives_every_teaching_day_on_its_weekday(school):
    first = school.planned()
    expected = weekdays("2030-09-02", "2031-01-31", MONDAY, without=("2030-10-28",))
    assert date(2030, 10, 28) not in expected
    assert school.dates(first) == expected
    # 14 April 2031 is Easter Monday, a public holiday.
    second = school.planned(term=2)
    assert school.dates(second) == weekdays(
        "2031-02-03", "2031-06-30", MONDAY, without=("2031-04-14",)
    )

    # A later start gives only the remaining dates; a group keeps all of its dates.
    late = school.planned([{"student_id": school.ben, "starts_on": "2030-11-01"}], weekday=TUESDAY)
    # Tuesday 24 December 2030 is a public holiday.
    assert school.dates(late) == weekdays(
        "2030-11-01", "2031-01-31", TUESDAY, without=("2030-12-24",)
    )
    group = school.planned(
        [school.cyril, {"student_id": school.dana, "starts_on": "2030-11-01"}],
        group_id=school.group,
        room_id=school.far,
        teacher_id=school.other,
        start="17:00",
    )
    assert school.dates(group) == expected
    rows = school.api.get(f"/api/school/timetable/{group['id']}/lessons").json()
    assert rows[0]["students"] == [school.cyril]
    assert rows[-1]["students"] == [school.cyril, school.dana]

    # The office changes a break and a term: the dated lessons follow.
    changed = {
        **YEAR,
        "term1_end": "2031-01-24",
        "breaks": [{"name": "Nová", "start": "2030-11-04", "end": "2030-11-08"}],
    }
    assert school.api.put("/api/school/years/2030", json=changed).status_code == 200
    assert school.dates(first) == weekdays(
        "2030-09-02", "2031-01-24", MONDAY, without=("2030-10-28", "2030-11-04")
    )


def test_a5_a_teacher_sees_only_their_own_students(school):
    school.planned([school.anna])
    school.planned([school.cyril], teacher_id=school.other, room_id=school.piano_room)

    mine = at(school.world, "school", school.world.login("ucitel@example.com"))
    seen = mine.get("/api/school/my/classes")
    assert seen.status_code == 200, seen.text
    assert seen.json()["students"] == [
        {
            "id": school.anna,
            "name": "novak 0",
            "parent_name": "Rodič novak",
            "phone": "+420 000 novak",
            "email": "novak@example.com",
        }
    ]
    [lesson] = seen.json()["lessons"]
    assert (lesson["course"], lesson["room"], lesson["building"]) == (
        "Housle",
        "Obyčejná",
        "Hlavní",
    )
    assert "smith" not in seen.text
    assert mine.get("/api/school/families").status_code == 403
    assert mine.get("/api/school/timetable?year=2030&term=1").status_code == 403
    assert mine.get("/api/school/my/timetable").status_code == 403


def test_a6_a_parent_sees_the_lessons_of_their_children(school):
    school.planned([school.anna])
    school.planned([school.cyril], teacher_id=school.other, room_id=school.piano_room)

    parent = school.sign_in_parent("smith@example.com")
    seen = parent.get("/api/school/my/timetable")
    assert seen.status_code == 200, seen.text
    cyril, dana = seen.json()
    assert (cyril["student_id"], dana["student_id"], dana["lessons"]) == (
        school.cyril,
        school.dana,
        [],
    )
    first = cyril["lessons"][0]
    assert (first["date"], first["start"], first["end"]) == ("2030-09-02", "15:00", "15:45")
    assert (first["course"], first["teacher"]) == ("Housle", "druhy@example.com")
    assert (first["building"], first["room"], first["status"]) == ("Hlavní", "Klavírní", "planned")
    assert "novak" not in seen.text
    assert parent.get("/api/school/my/classes").status_code == 403
    assert parent.get("/api/school/timetable?year=2030&term=1").status_code == 403


def test_a7_the_sample_command_adds_a_timetable_that_follows_every_rule(world, monkeypatch):
    director = world.director()
    world.deliver("school")
    api = at(world, "school", director)

    def load():
        for service in sample.SERVICES:
            monkeypatch.setenv("SERVICE", service)
            monkeypatch.setenv("DATABASE_URL", world.app(service).state.settings.database_url)
            assert sample.main() == 0

    def timetable():
        return api.get("/api/school/timetable?year=2026&term=1").json()

    load()
    lessons = timetable()
    groups = {g["id"] for g in api.get("/api/school/courses").json()["groups"]}
    assert {lesson["group_id"] for lesson in lessons} - {None} == groups
    assert all(lesson["students"] for lesson in lessons)
    families = api.get("/api/school/families").json()
    students = {s["id"] for f in families for s in f["students"]}
    individual = [lesson for lesson in lessons if lesson["instrument_id"]]
    assert {lesson["students"][0]["student_id"] for lesson in individual} == students

    # Every lesson passes the same rules as one typed by hand, against all the others.
    for lesson in lessons:
        response = api.put(f"/api/school/timetable/{lesson['id']}", json=lesson)
        assert response.status_code == 200, (lesson, response.text)

    load()  # a second run adds nothing
    assert [lesson["id"] for lesson in timetable()] == [lesson["id"] for lesson in lessons]
