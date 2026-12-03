"""Who may call what (AD-3, INV-4)."""

import uuid

from fastapi.routing import APIRoute

from app import api, bank_api, card_api, family_api
from songthrush_common import testing

from .conftest import ok, refused

OFFICE = [
    ("GET", "/bank/rows"),
    ("GET", "/credits"),
    ("GET", "/invoices"),
    ("GET", "/invoices/preview"),
    ("GET", "/invoices/{invoice_id}"),
    ("GET", "/terms"),
    ("GET", "/unpaid"),
    ("POST", "/bank/files"),
    ("POST", "/bank/rows/{row_id}/aside"),
    ("POST", "/bank/rows/{row_id}/assign"),
    ("POST", "/bank/rows/{row_id}/undo"),
    ("POST", "/credits/{credit_id}/repaid"),
    ("POST", "/invoices/issue"),
]
PARENT = [
    ("GET", "/family/invoices"),
    ("GET", "/family/invoices/{invoice_id}"),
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
}


def call(office, role, method, template, family=None):
    path = template
    for name in ("invoice_id", "row_id", "credit_id", "payment_id"):
        path = path.replace("{%s}" % name, ID)
    if path == "/invoices/preview":
        path += f"?term_id={ID}"
    return office.call(role, method, path, family, json=BODIES.get(template))


def test_every_endpoint_is_listed_here():
    declared = sorted(
        (method, route.path)
        for module in (api, bank_api, family_api, card_api)
        for route in module.router.routes
        if isinstance(route, APIRoute)
        for method in route.methods
    )
    assert declared == sorted(OFFICE + PARENT + PUBLIC)


def test_office_endpoints(office):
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
