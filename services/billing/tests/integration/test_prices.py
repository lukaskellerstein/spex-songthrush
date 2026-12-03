import uuid

import pytest
from sqlalchemy import select

from app.db.models import shared
from app.events import catalog
from common import testing

pytestmark = pytest.mark.integration


def make_course(db) -> str:
    course = str(uuid.uuid4())
    data = {
        "course_id": course,
        "kind": "individual",
        "instrument": "piano",
        "minutes": 45,
        "name_cs": "Klavír",
        "name_en": "Piano",
    }
    testing.deliver(db, shared, catalog.course_changed, "course_changed", data)
    return course


def test_director_writes_prices_and_office_reads(client, db):
    body = {"school_year_id": str(uuid.uuid4()), "course_id": make_course(db), "amount": 7800}
    office = testing.headers("office")
    director = testing.headers("director")
    assert client.put("/prices", json=body, headers=office).status_code == 403
    assert client.put("/prices", json=body, headers=director).status_code == 200
    assert client.put("/prices", json=body | {"amount": 8000}, headers=director).status_code == 200
    assert [p["amount"] for p in client.get("/prices", headers=office).json()] == [8000]
    assert client.get("/prices", headers=testing.headers("teacher")).status_code == 403
    with db.transaction() as session:
        audit = session.execute(select(shared.audit).order_by(shared.audit.c.seq)).all()
    assert [(a.before, a.after) for a in audit] == [
        ({"amount": None}, {"amount": 7800}),
        ({"amount": 7800}, {"amount": 8000}),
    ]
