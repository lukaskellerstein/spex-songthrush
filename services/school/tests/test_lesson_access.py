"""Who may call the lesson endpoints (AD-3, INV-4)."""

import uuid

from app import lessons_api, makeups_api, reenrolment_api
from songthrush_common import testing

from .conftest import refused
from .test_access import concrete
from .test_joining_access import declared

PARENT = [
    ("GET", "/family/lessons"),
    ("GET", "/family/reenrolments"),
    ("POST", "/family/lessons/{lesson_id}/excuse"),
    ("POST", "/family/makeups"),
    ("POST", "/family/makeups/{lesson_id}/cancel"),
    ("POST", "/family/reenrolments/{enrolment_id}/confirm"),
    ("POST", "/family/reenrolments/{enrolment_id}/decline"),
]
OFFICE = [
    ("GET", "/lessons/to-move"),
    ("GET", "/reenrolments/{term_id}"),
    ("POST", "/cancellations"),
    ("POST", "/lessons/{lesson_id}/excuse"),
    ("POST", "/lessons/{lesson_id}/move"),
    ("POST", "/reenrolments/{term_id}/notify"),
    ("POST", "/reenrolments/{enrolment_id}/confirm"),
    ("POST", "/reenrolments/{enrolment_id}/decline"),
    ("PUT", "/reenrolments/{term_id}"),
]
STAFF = [
    ("DELETE", "/makeup-times/{time_id}"),
    ("GET", "/lessons"),
    ("GET", "/makeup-times"),
    ("GET", "/trials"),
    ("GET", "/unmarked"),
    ("POST", "/lessons/{lesson_id}/cancel"),
    ("POST", "/makeup-times"),
    ("PUT", "/lessons/{lesson_id}/marks"),
]
TEACHER = [("GET", "/teaching/students")]
SERVICE = [
    ("GET", "/internal/months/{month}"),
    ("POST", "/internal/months/{month}/close"),
]

# Valid bodies and queries, so that nothing but the access decides the answer.
ID = str(uuid.uuid4())
BODIES = {
    "/family/lessons/{lesson_id}/excuse": {"student_id": ID},
    "/family/makeups": {"lesson_id": ID, "makeup_time_id": ID},
    "/cancellations": {"from": "2026-09-01", "to": "2026-09-01", "by": "school"},
    "/lessons/{lesson_id}/move": {"date": "2026-09-09", "start": "15:00", "room_id": ID},
    "/lessons/{lesson_id}/excuse": {"student_id": ID},
    "/reenrolments/{term_id}": {"deadline": "2027-01-15"},
    "/lessons/{lesson_id}/cancel": {"by": "teacher"},
    "/lessons/{lesson_id}/marks": {"students": [{"student_id": ID, "mark": "attended"}]},
    "/makeup-times": {"date": "2026-09-15", "start": "15:00", "minutes": 45, "room_id": ID},
}


def request(town, role, method, template, user_id=None):
    path = concrete(template)
    if "{month}" in template:
        path = template.replace("{month}", "2026-07")
    if template in ("/lessons", "/trials"):
        path += "?from=2026-09-01&to=2026-09-30"
    body = BODIES.get(template) if method in ("POST", "PUT") else None
    return town.call(role, method, path, user_id, json=body)


def test_every_lesson_endpoint_is_listed_here():
    everything = PARENT + OFFICE + STAFF + TEACHER + SERVICE
    assert declared(lessons_api, makeups_api, reenrolment_api) == sorted(everything)


def test_each_endpoint_admits_its_roles_only(town):
    allowed = [
        (PARENT, {"parent"}),
        (OFFICE, {"office", "director"}),
        (STAFF, {"office", "director", "teacher"}),
        (TEACHER, {"teacher"}),
        (SERVICE, {"service"}),
    ]
    for routes, roles in allowed:
        for method, template in routes:
            refused(request(town, None, method, template), 401, "not_signed_in")
            for role in ("parent", "teacher", "office", "director", "service"):
                response = request(town, role, method, template)
                what = (role, method, template, response.text)
                if role not in roles:
                    refused(response, 403, "forbidden")
                else:
                    assert response.status_code not in (401, 403), what


def test_another_parent_and_another_teacher_get_nothing(town):
    who, stranger = town.enrol(1), town.enrol(2, teacher_id=town.jana, room_id=town.piano_room,
                                             start="17:00")
    mine = town.lessons(teacher_id=town.petr)[0]
    created_time = town.makeup_time("2026-09-15")
    town.put(f"/reenrolments/{town.term2['id']}", {"deadline": "2027-01-15"})
    other = stranger["family"]
    base = f"/family/lessons/{mine['id']}/excuse"
    for body in ({"student_id": who["student"]}, {"student_id": stranger["student"]}):
        refused(town.as_parent(other, "POST", base, body), 404, "lesson_not_found")
    refused(
        town.as_parent(other, "POST", "/family/makeups",
                       {"lesson_id": mine["id"], "makeup_time_id": created_time["id"]}),
        404, "lesson_not_found",
    )
    refused(town.as_parent(other, "POST", f"/family/makeups/{mine['id']}/cancel"), 404,
            "lesson_not_found")
    for action in ("confirm", "decline"):
        refused(
            town.as_parent(other, "POST", f"/family/reenrolments/{who['enrolment']}/{action}"),
            404, "reenrolment_not_found",
        )
    for path in ("/family/lessons", "/family/reenrolments"):
        response = town.as_parent(other, "GET", path)
        assert response.status_code == 200 and who["student"] not in response.text
        assert "Dítě 1" not in response.text
    refused(town.as_parent(uuid.uuid4(), "GET", "/family/lessons"), 404, "family_not_found")
    stranger_headers = testing.headers("parent")
    refused(town.http.get("/family/lessons", headers=stranger_headers), 404, "family_not_found")

    # Jana sees and changes nothing of Petr's.
    jana = town.jana
    refused(town.mark(mine, role="teacher", user_id=jana), 404, "lesson_not_found")
    refused(town.cancel(mine, role="teacher", user_id=jana), 404, "lesson_not_found")
    refused(
        town.delete(f"/makeup-times/{created_time['id']}", role="teacher", user_id=jana), 404,
        "makeup_time_not_found",
    )
    seen = town.lessons(role="teacher", user_id=jana, teacher_id=town.petr)
    assert {r["teacher_id"] for r in seen} == {jana}
    for path in ("/teaching/students", "/makeup-times"):
        response = town.get(path, role="teacher", user_id=jana, params={"teacher_id": town.petr})
        assert response.status_code == 200 and who["student"] not in response.text
        assert created_time["id"] not in response.text and "Dítě 1" not in response.text


def test_lesson_changes_need_the_csrf_header(town):
    headers = testing.headers("office")
    del headers["X-Requested-With"]
    refused(town.http.post("/cancellations", json={}, headers=headers), 403,
            "csrf_header_missing")
