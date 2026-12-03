"""Who may call what (AD-3, INV-4)."""

import uuid

import httpx
from fastapi.routing import APIRoute

from app import api, bank_api, card_api, family_api, instruments_api, pay_api, privacy
from songthrush_common import testing
from songthrush_common.client import ServiceClient

from .conftest import ok, refused

OFFICE = [
    ("DELETE", "/rentals/{rental_id}"),
    ("GET", "/bank/rows"),
    ("GET", "/credits"),
    ("GET", "/hold"),
    ("POST", "/hold/clear"),
    ("GET", "/invoices"),
    ("GET", "/invoices/preview"),
    ("GET", "/instruments"),
    ("GET", "/invoices/{invoice_id}"),
    ("GET", "/months"),
    ("GET", "/months/{month}/pay.csv"),
    ("GET", "/numbers/unpaid"),
    ("GET", "/rentable"),
    ("GET", "/rental-prices"),
    ("GET", "/rentals"),
    ("GET", "/teacher-rates"),
    ("GET", "/terms"),
    ("GET", "/unpaid"),
    ("POST", "/bank/files"),
    ("POST", "/bank/rows/{row_id}/aside"),
    ("POST", "/bank/rows/{row_id}/assign"),
    ("POST", "/bank/rows/{row_id}/undo"),
    ("POST", "/credits/{credit_id}/repaid"),
    ("POST", "/instruments"),
    ("POST", "/instruments/{instrument_id}/rent"),
    ("POST", "/invoices/issue"),
    ("POST", "/months/{month}/close"),
    ("POST", "/rentals/{rental_id}/deposit-repaid"),
    ("POST", "/rentals/{rental_id}/return"),
    ("PUT", "/instruments/{instrument_id}"),
]
DIRECTOR = [
    ("PUT", "/rental-prices"),
    ("PUT", "/teachers/{teacher_id}/rates"),
]
PARENT = [
    ("GET", "/family/invoices"),
    ("GET", "/family/invoices/{invoice_id}"),
    ("GET", "/family/rentals"),
    ("POST", "/family/invoices/{invoice_id}/pay"),
]
PUBLIC = [
    ("GET", "/fakecard/{payment_id}"),
    ("POST", "/card/callback"),
    ("POST", "/fakecard/{payment_id}"),
]
ID = str(uuid.uuid4())
# Valid bodies and queries, so that nothing but the access decides the answer.
BODIES = {
    "/invoices/issue": {"term_id": ID},
    "/bank/rows/{row_id}/aside": {"note": "x"},
    "/bank/rows/{row_id}/assign": {"invoice_id": ID},
    "/instruments": {"number": "V-1", "kind": "flute", "condition": "x"},
    "/instruments/{instrument_id}": {"number": "V-1", "kind": "flute", "condition": "x"},
    "/instruments/{instrument_id}/rent": {"student_id": ID, "term_id": ID},
    "/rentals/{rental_id}/return": {"good": True, "condition": "x", "repair": False},
    "/rental-prices": {"rent": 900, "deposit": 2000},
    "/teachers/{teacher_id}/rates": {"valid_from": "2026-09-01", "individual": 1, "group": 1},
}


def call(office, role, method, template, family=None):
    path = template
    for name in (
        "invoice_id",
        "row_id",
        "credit_id",
        "payment_id",
        "instrument_id",
        "rental_id",
        "teacher_id",
    ):
        path = path.replace("{%s}" % name, ID)
    path = path.replace("{month}", "2026-07")
    # GET /instruments and the like take no body.
    body = BODIES.get(template) if method != "GET" else None
    if path == "/invoices/preview":
        path += f"?term_id={ID}"
    return office.call(role, method, path, family, json=body)


SERVICE = [("GET", "/internal/families/{family_id}/export")]


def test_only_services_may_export(office):
    path = f"/internal/families/{ID}/export"
    refused(office.get(path, role=None), 401, "not_signed_in")
    for role in ("parent", "teacher", "office", "director"):
        refused(office.get(path, role=role), 403, "forbidden")
    assert office.get(path, role="service").status_code == 200


def test_every_endpoint_is_listed_here():
    declared = sorted(
        (method, route.path)
        for module in (api, bank_api, family_api, card_api, instruments_api, pay_api, privacy)
        for route in module.router.routes
        if isinstance(route, APIRoute)
        for method in route.methods
    )
    assert declared == sorted(OFFICE + DIRECTOR + PARENT + PUBLIC + SERVICE)


def test_director_endpoints(office):
    for method, template in DIRECTOR:
        refused(call(office, None, method, template), 401, "not_signed_in")
        for role in ("teacher", "office"):
            refused(call(office, role, method, template), 403, "forbidden")
        refused(call(office, "parent", method, template, uuid.uuid4()), 403, "forbidden")
        assert call(office, "director", method, template).status_code not in (401, 403)


def test_office_endpoints(office):
    # Closing a month asks school, which is not there.
    office.app.state.school = ServiceClient(
        "http://school",
        office.app.state.settings,
        transport=httpx.MockTransport(lambda request: httpx.Response(500)),
    )
    for method, template in OFFICE:
        refused(call(office, None, method, template), 401, "not_signed_in")
        refused(call(office, "teacher", method, template), 403, "forbidden")
        refused(call(office, "parent", method, template, uuid.uuid4()), 403, "forbidden")
        for role in ("office", "director"):
            response = call(office, role, method, template)
            assert response.status_code not in (401, 403), (role, method, template)


def test_parent_endpoints(office):
    for method, template in PARENT:
        refused(call(office, None, method, template), 401, "not_signed_in")
        for role in ("teacher", "office", "director"):
            refused(call(office, role, method, template), 403, "forbidden")
        response = call(office, "parent", method, template, uuid.uuid4())
        assert response.status_code not in (401, 403)


def test_a_parent_reaches_only_the_own_family(office):
    family = office.two_children()
    other = office.family(2)
    office.enrol(other, 3)
    mine, theirs = office.issue()
    assert (mine["family_id"], theirs["family_id"]) == (family, other)
    assert [i["id"] for i in ok(office.parent(family, "GET", "/family/invoices"))] == [mine["id"]]
    for method, path in (
        ("GET", f"/family/invoices/{theirs['id']}"),
        ("POST", f"/family/invoices/{theirs['id']}/pay"),
    ):
        refused(office.parent(family, method, path), 404, "invoice_not_found")
    refused(office.parent(family, "GET", f"/family/invoices/{ID}"), 404, "invoice_not_found")
    # A parent token without a family sees nothing.
    nobody = testing.headers("parent")
    assert office.http.get("/family/invoices", headers=nobody).json() == []
    refused(office.http.get(f"/family/invoices/{mine['id']}", headers=nobody), 404,
            "invoice_not_found")
