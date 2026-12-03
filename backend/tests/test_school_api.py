import threading

import pytest
from fastapi.testclient import TestClient

from school_world import D, T, THU, World, at
from st_common import events
from st_common.errors import ApiError
from st_school import lessons, main, models


@pytest.fixture
def two_families(school_db):
    with school_db.session() as s:
        w = World(s)
        a = w.enrol()
        b = w.enrol(email="b@example.com", child="Bara", weekday=THU, teacher=w.boris)
        ids = {
            "fam_a": s.get(models.Student, a.student_id).family_id,
            "fam_b": s.get(models.Student, b.student_id).family_id,
            "part_a": w.parts(a)[0][0].id, "part_b": w.parts(b)[0][0].id,
            "student_b": b.student_id,
        }
        ids.update(anna=w.anna.id, boris=w.boris.id, piano=w.piano.id, course=w.piano_course.id)
    return school_db, ids


def client(db, role=None, family=None, user="u1"):
    headers = {} if role is None else {"x-user-id": user, "x-role": role, "x-family-id": family or ""}
    return TestClient(main.create(db), headers=headers)


def test_a_parent_cannot_touch_another_family(two_families):
    db, ids = two_families
    mine = client(db, "parent", ids["fam_a"])
    assert mine.post(f"/api/school/me/lessons/{ids['part_b']}/excuse").status_code == 404
    assert mine.patch(f"/api/school/me/students/{ids['student_b']}", json={"photo_consent": True}).status_code == 404
    page = mine.get("/api/school/me").text
    assert "Eliska" in page and "Bara" not in page and "Bara" not in mine.get("/api/school/me/export").text
    assert mine.get(f"/api/school/families/{ids['fam_b']}").status_code == 403


def test_a_teacher_reaches_only_their_own_lessons_and_students(two_families):
    db, ids = two_families
    anna = client(db, "teacher", user=ids["anna"])
    assert [x["name"] for x in anna.get("/api/school/teacher/students").json()] == ["Eliska"]
    r = anna.post(f"/api/school/teacher/participants/{ids['part_b']}/mark", json={"note": "x"})
    assert r.status_code == 404
    assert anna.get("/api/school/applications").status_code == 403
    assert "Bara" not in anna.get("/api/school/teacher/lessons?first=2026-09-01&last=2026-09-30").text


def test_anonymous_visitors_only_get_the_public_pages(two_families):
    db, ids = two_families
    nobody = client(db)
    assert nobody.get("/api/school/public/courses").status_code == 200
    assert nobody.get("/api/school/me").status_code == 401
    assert nobody.get("/api/school/families").status_code == 401


def test_applying_with_a_known_email_does_not_change_the_contact(two_families):
    db, ids = two_families
    r = client(db).post("/api/school/public/applications", json={
        "parent_name": "Intruder", "email": "JANA@example.com", "phone": "000", "language": "en",
        "child_name": "Nova", "birth_date": "2019-01-01", "course_id": ids["course"], "duration": 30,
        "preferred": "", "experience": ""})
    assert r.json() == {"received": True}
    with db.session() as s:
        family = s.get(models.Family, ids["fam_a"])
        assert (family.phone, family.language) == ("777", "cs")


def test_two_families_booking_one_time_at_once_only_one_wins(two_families):
    db, ids = two_families
    with db.session() as s:
        b = s.get(models.Participant, ids["part_b"])
        slot = s.get(models.Slot, s.get(models.Enrolment, b.enrolment_id).slot_id)
        slot.teacher_id = ids["anna"]
        for part in ("part_a", "part_b"):
            lessons.cancel(s, s.get(models.Participant, ids[part]).lesson_id, by="teacher")
        free = lessons.offer_free_time(s, ids["anna"], ids["piano"], D(2026, 9, 17), T(18), 45).id
    outcomes, gate = [], threading.Barrier(2)

    def attempt(family, part):
        gate.wait()
        try:
            with db.session() as s:
                lessons.book(s, ids[family], ids[part], free)
            outcomes.append("booked")
        except ApiError as e:
            outcomes.append(e.code)

    threads = [threading.Thread(target=attempt, args=a) for a in (("fam_a", "part_a"), ("fam_b", "part_b"))]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(outcomes) == ["booked", "time_taken"]


def test_office_screens_and_director_numbers_answer(two_families):
    db, ids = two_families
    office = client(db, "office")
    for path in ("setup", "families", "applications", "lessons?first=2026-09-01&last=2026-09-07",
                 "lessons/to-move", "concerts", "stats", f"families/{ids['fam_a']}"):
        assert office.get(f"/api/school/{path}").status_code == 200, path
    setup = office.get("/api/school/setup").json()
    term = setup["years"][0]["terms"][0]["id"]
    assert len(office.get(f"/api/school/slots?term_id={term}").json()) == 2
    stats = office.get(f"/api/school/stats?term_id={term}").json()
    piano = next(c for c in stats["courses"] if c["id"] == ids["course"])
    assert piano["students"] == 2 and stats["rooms"]


def test_events_from_other_services(school_db):
    with school_db.session() as s:
        World(s)
    app = main.create(school_db)

    def send(i, type_, payload):
        events.dispatch(school_db, app.state.handlers, i, type_, payload)

    send("1", "account.saved", {"id": "t9", "role": "teacher", "email": "n@example.com", "name": "Nina", "active": True})
    send("2", "account.saved", {"id": "o1", "role": "office", "email": "o@example.com", "name": "O", "active": True})
    send("3", "month.closed", {"year": 2026, "month": 9})
    with school_db.session() as s:
        assert s.get(models.Teacher, "t9").name == "Nina" and s.get(models.Teacher, "o1") is None
        assert s.get(models.ClosedMonth, (2026, 9))
