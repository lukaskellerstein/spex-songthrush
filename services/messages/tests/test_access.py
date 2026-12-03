"""Who may call what (AD-3, INV-4)."""

import uuid

from fastapi.routing import APIRoute

from app import api
from songthrush_common import testing

from .conftest import ok, refused, uid
from .test_log_and_choices import ALL_ON

OFFICE = [
    ("GET", "/bulk/targets"),
    ("GET", "/log"),
    ("POST", "/bulk"),
    ("POST", "/bulk/preview"),
]
PARENT = [
    ("GET", "/family/preferences"),
    ("PUT", "/family/preferences"),
]
# Valid bodies, so that nothing but the access decides the answer.
BODIES = {
    ("POST", "/bulk"): {
        "id": str(uuid.uuid4()),
        "to": "school",
        "subject_cs": "x",
        "body_cs": "y",
    },
    ("POST", "/bulk/preview"): {"to": "school"},
    ("PUT", "/family/preferences"): ALL_ON,
}


def call(world, role, method, path, family=None):
    headers = testing.headers(role, family_id=family) if role else dict(testing.CSRF_HEADERS)
    return world.http.request(method, path, headers=headers, json=BODIES.get((method, path)))


def test_every_endpoint_is_listed_here():
    declared = sorted(
        (method, route.path)
        for route in api.router.routes
        if isinstance(route, APIRoute)
        for method in route.methods
    )
    assert declared == sorted(OFFICE + PARENT)


def test_office_endpoints(world):
    for method, path in OFFICE:
        refused(call(world, None, method, path), 401, "not_signed_in")
        refused(call(world, "teacher", method, path), 403, "forbidden")
        refused(call(world, "parent", method, path, uid(1)), 403, "forbidden")
        for role in ("office", "director"):
            assert call(world, role, method, path).status_code not in (401, 403), (role, path)


def test_parent_endpoints(world):
    for method, path in PARENT:
        refused(call(world, None, method, path), 401, "not_signed_in")
        for role in ("teacher", "office", "director"):
            refused(call(world, role, method, path), 403, "forbidden")
        assert call(world, "parent", method, path, uid(1)).status_code == 200


def test_a_parent_reaches_only_the_own_family(world):
    mine, theirs = uid(1), uid(2)
    off = {"email": ALL_ON["email"], "sms": {"lesson_cancellation": False}}
    ok(world.parent(mine, "PUT", "/family/preferences", json=off))
    # There is no way to name another family: what is sent along is ignored.
    response = world.parent(theirs, "GET", f"/family/preferences?family_id={mine}")
    assert ok(response) == ALL_ON
    ok(world.parent(theirs, "PUT", "/family/preferences", json=ALL_ON))
    assert ok(world.parent(mine, "GET", "/family/preferences")) == off


def test_unsafe_requests_need_the_csrf_header(world):
    headers = testing.headers("office")
    del headers["X-Requested-With"]
    response = world.http.post("/bulk", headers=headers, json=BODIES[("POST", "/bulk")])
    refused(response, 403, "csrf_header_missing")
