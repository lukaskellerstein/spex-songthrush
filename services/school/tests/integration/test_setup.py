import pytest

from app.db.models import shared
from common import testing

pytestmark = pytest.mark.integration


def test_building_and_room(client, office):
    building = client.post("/buildings", json={"name": "Hlavní"}, headers=office).json()
    room = {"building_id": building["id"], "name": "1", "capacity": 4, "has_piano": True}
    assert client.post("/rooms", json=room, headers=office).status_code == 201
    assert client.post("/rooms", json=room, headers=office).status_code == 409
    teacher = testing.headers("teacher")
    assert [r["name"] for r in client.get("/rooms", headers=teacher).json()] == ["1"]
    assert client.post("/rooms", json=room, headers=teacher).status_code == 403
    assert client.get("/rooms", headers=testing.headers("parent")).status_code == 403


def test_terms_do_not_overlap_and_are_published(client, office, db):
    year = client.post("/years", json={"label": "2026/27"}, headers=office).json()
    term = {"school_year_id": year["id"], "number": 1, "first_day": "2026-09-01"}
    assert (
        client.post("/terms", json=term | {"last_day": "2027-01-31"}, headers=office).status_code
        == 201
    )
    second = term | {"number": 2, "first_day": "2027-01-31", "last_day": "2027-06-30"}
    assert client.post("/terms", json=second, headers=office).json()["code"] == "terms_overlap"
    (event,) = testing.published(db, shared, "term_changed")
    assert event["year_label"] == "2026/27" and event["first_day"] == "2026-09-01"


def test_course_needs_both_names_and_a_valid_length(client, office):
    course = {"kind": "individual", "instrument": "piano", "minutes": 45}
    names = {"name_cs": "Klavír 45", "name_en": "Piano 45"}
    assert client.post("/courses", json=course | names, headers=office).status_code == 201
    for bad in ({"name_cs": "Klavír"}, names | {"minutes": 50}, names | {"instrument": "harp"}):
        assert client.post("/courses", json=course | bad, headers=office).status_code == 400


def family(client, office, email):
    body = {"language": "en", "contacts": [{"name": "P", "email": email}]}
    return client.post("/families", json=body, headers=office)


def test_parent_reaches_only_their_own_family(client, office):
    first = family(client, office, "a@example.test").json()
    second = family(client, office, "b@example.test").json()
    parent = testing.headers("parent", family_id=first["id"])
    assert client.get(f"/families/{first['id']}", headers=parent).status_code == 200
    assert client.get(f"/families/{second['id']}", headers=parent).status_code == 404
    body = {"language": "cs", "contacts": [{"name": "X", "email": "b@example.test"}]}
    assert client.put(f"/families/{second['id']}", json=body, headers=parent).status_code == 404
    # An address belongs to one family.
    assert client.put(f"/families/{first['id']}", json=body, headers=parent).status_code == 409
    assert client.get("/families", headers=parent).status_code == 403
