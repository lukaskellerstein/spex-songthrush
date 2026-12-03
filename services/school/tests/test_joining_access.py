"""Who may call the joining endpoints (AD-3, INV-4)."""

import uuid

from fastapi.routing import APIRoute

from app import apply_api, family_api, office_api
from songthrush_common import testing

from .conftest import refused
from .test_access import concrete

PUBLIC = [("GET", "/apply/options"), ("POST", "/apply")]
PARENT = [
    ("GET", "/family"),
    ("POST", "/family/offers/{offer_id}/accept"),
    ("POST", "/family/offers/{offer_id}/decline"),
    ("PUT", "/family"),
    ("PUT", "/family/students/{student_id}"),
]
OFFICE = [
    ("DELETE", "/groups/{group_id}"),
    ("GET", "/applications"),
    ("GET", "/attention"),
    ("GET", "/families"),
    ("GET", "/families/{family_id}"),
    ("GET", "/groups"),
    ("GET", "/waiting-lists"),
    ("POST", "/applications/{application_id}/close"),
    ("POST", "/applications/{application_id}/offer"),
    ("POST", "/applications/{application_id}/queue"),
    ("POST", "/applications/{application_id}/trial"),
    ("POST", "/families"),
    ("POST", "/families/{family_id}/applications"),
    ("POST", "/families/{family_id}/left"),
    ("POST", "/families/{family_id}/return"),
    ("POST", "/families/{family_id}/students"),
    ("POST", "/groups"),
    ("POST", "/groups/{group_id}/change"),
    ("POST", "/enrolments/{enrolment_id}/change"),
    ("POST", "/enrolments/{enrolment_id}/end"),
    ("POST", "/offers/{offer_id}/withdraw"),
    ("PUT", "/families/{family_id}"),
    ("PUT", "/students/{student_id}"),
]
# Valid bodies, so that nothing but the access decides the answer.
CHANGE = {
    "from": "2026-09-01", "teacher_id": str(uuid.uuid4()), "room_id": str(uuid.uuid4()),
    "weekday": 0, "start": "15:00",
}
BODIES = {
    ("POST", "/groups/{group_id}/change"): CHANGE,
    ("POST", "/enrolments/{enrolment_id}/change"): CHANGE,
    ("POST", "/enrolments/{enrolment_id}/end"): {"from": "2026-09-01"},
    ("PUT", "/family"): {
        "parent_name": "A", "email": "a@b.cz", "phone": "1", "language": "cs",
    },
    ("PUT", "/family/students/{student_id}"): {"name": "A", "birth_date": "2018-01-01"},
}


def declared(*modules) -> list[tuple[str, str]]:
    return sorted(
        (method, route.path)
        for module in modules
        for route in module.router.routes
        if isinstance(route, APIRoute)
        for method in route.methods
    )


def test_every_joining_endpoint_is_listed_here():
    assert declared(apply_api, family_api, office_api) == sorted(PUBLIC + PARENT + OFFICE)


def test_office_endpoints(town):
    for method, template in OFFICE:
        path = concrete(template)
        refused(town.call(None, method, path), 401, "not_signed_in")
        for role in ("parent", "teacher"):
            refused(town.call(role, method, path), 403, "forbidden")
        # The owner of nothing here, with a family of their own.
        headers = testing.headers("parent", family_id=uuid.uuid4())
        refused(town.http.request(method, path, headers=headers), 403, "forbidden")
        for role in ("office", "director"):
            response = town.call(role, method, path)
            assert response.status_code not in (401, 403), (role, method, path, response.text)


def test_parent_endpoints(town):
    application = town.applicant(1)
    stranger = town.applicant(2)["family"]["id"]
    town.offer(application)
    offer_id = town.application(application["id"])["offer"]["id"]
    for method, template in PARENT:
        path = template.replace("{offer_id}", offer_id).replace(
            "{student_id}", application["student"]["id"]
        )
        body = BODIES.get((method, template))
        refused(town.call(None, method, path, json=body), 401, "not_signed_in")
        for role in ("teacher", "office", "director"):
            refused(town.call(role, method, path, json=body), 403, "forbidden")
        response = town.as_parent(stranger, method, path, body)
        if "{" in template:  # another family's offer or child
            assert response.status_code == 404, (method, path, response.text)
        elif method == "GET":
            assert application["id"] not in response.text
    seen = town.application(application["id"])
    assert (seen["status"], seen["student"], seen["family"]["id"]) == (
        "offered",
        application["student"],
        application["family"]["id"],
    )


def test_the_options_of_the_form_are_public(town):
    assert town.call(None, "GET", "/apply/options").status_code == 200


def test_joining_changes_need_the_csrf_header(town):
    headers = testing.headers("office")
    del headers["X-Requested-With"]
    refused(town.http.post("/families", json={}, headers=headers), 403, "csrf_header_missing")
