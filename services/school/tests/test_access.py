"""Who may call what (AD-3)."""

import re
import uuid

from fastapi.routing import APIRoute

from app import api
from .conftest import refused
from songthrush_common import testing

SAFE = {"GET", "HEAD", "OPTIONS"}


def routes(safe: bool) -> list[tuple[str, str]]:
    return sorted(
        (method, route.path)
        for route in api.router.routes
        if isinstance(route, APIRoute)
        for method in route.methods
        if (method in SAFE) == safe
    )


def concrete(path: str) -> str:
    return re.sub(r"\{\w+\}", str(uuid.uuid4()), path)


UNSAFE = [
    ("DELETE", "/years/{year_id}/breaks/{break_id}"),
    ("POST", "/buildings"),
    ("POST", "/buildings/{building_id}/rooms"),
    ("POST", "/years"),
    ("POST", "/years/{year_id}/breaks"),
    ("POST", "/years/{year_id}/prices/copy"),
    ("PUT", "/buildings/{building_id}"),
    ("PUT", "/courses/{course_id}"),
    ("PUT", "/rooms/{room_id}"),
    ("PUT", "/teachers/{teacher_id}/availability"),
    ("PUT", "/teachers/{teacher_id}/instruments"),
    ("PUT", "/years/{year_id}"),
    ("PUT", "/years/{year_id}/prices"),
]


def test_every_change_is_refused_to_strangers_parents_and_teachers(school):
    assert routes(safe=False) == UNSAFE  # a new one is covered here
    for method, template in UNSAFE:
        path = concrete(template)
        # A valid body, so that the one endpoint a teacher may reach gets to its owner check.
        body = {"availability": []} if template.endswith("/availability") else None
        refused(school.call(None, method, path, json=body), 401, "not_signed_in")
        refused(school.call("parent", method, path, json=body), 403, "forbidden")
        refused(school.call("teacher", method, path, json=body), 403, "forbidden")


def test_reading(school):
    allowed = {
        "/years": ("office", "director", "teacher"),
        "/buildings": ("office", "director", "teacher"),
        "/courses": ("office", "director"),
        "/years/{year_id}/prices": ("office", "director"),
        "/teachers": ("office", "director"),
        "/teachers/me": ("teacher",),
    }
    assert [path for _, path in routes(safe=True)] == sorted(allowed)
    for template, roles in allowed.items():
        path = concrete(template)
        refused(school.call(None, "GET", path), 401, "not_signed_in")
        for role in ("parent", "office", "director", "teacher"):
            response = school.get(path, role=role)
            if role in roles:
                assert response.status_code not in (401, 403), (role, path, response.text)
            else:
                refused(response, 403, "forbidden")


def test_changes_need_the_csrf_header(school):
    headers = testing.headers("office")
    del headers["X-Requested-With"]
    response = school.http.post("/buildings", json={"name": "x"}, headers=headers)
    refused(response, 403, "csrf_header_missing")
