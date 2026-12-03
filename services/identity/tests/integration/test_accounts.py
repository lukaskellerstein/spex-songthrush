import uuid

import pytest

from common import testing
from tests.helpers import make_parent

pytestmark = pytest.mark.integration

DIRECTOR = testing.headers("director")
OFFICE = testing.headers("office")


def new(role: str, email: str, **extra):
    return {"email": email, "name": "N", "role": role, "password": "long enough password"} | extra


def test_director_makes_office_and_office_makes_teachers(client):
    office = client.post("/accounts", json=new("office", "o@example.test"), headers=DIRECTOR)
    assert office.status_code == 201
    teacher = new("teacher", "t@example.test", teacher_id=str(uuid.uuid4()))
    assert client.post("/accounts", json=teacher, headers=OFFICE).status_code == 201
    refused = client.post("/accounts", json=new("office", "p@example.test"), headers=OFFICE)
    assert refused.status_code == 403
    for role in ("teacher", "parent"):
        headers = testing.headers(role)
        assert client.get("/accounts", headers=headers).status_code == 403


def test_creator_can_reset_and_disable(client):
    office = client.post("/accounts", json=new("office", "o@example.test"), headers=DIRECTOR).json()
    url = f"/accounts/{office['id']}"
    password = {"password": "another long password"}
    assert client.post(f"{url}/password", json=password, headers=OFFICE).status_code == 403
    assert client.post(f"{url}/password", json=password, headers=DIRECTOR).status_code == 200
    sign_in = {"email": "o@example.test", "password": "another long password"}
    assert client.post("/sign-in/password", json=sign_in).status_code == 200
    assert client.post(f"{url}/disable", headers=DIRECTOR).status_code == 200
    assert client.post("/sign-in/password", json=sign_in).status_code == 401


def test_same_email_once_as_parent_and_once_as_staff(client, db):
    make_parent(db, "both@example.test")
    first = client.post("/accounts", json=new("office", "both@example.test"), headers=DIRECTOR)
    again = client.post("/accounts", json=new("office", "both@example.test"), headers=DIRECTOR)
    assert (first.status_code, again.status_code) == (201, 409)


def test_short_password_is_refused(client):
    body = new("office", "o@example.test") | {"password": "short"}
    answer = client.post("/accounts", json=body, headers=DIRECTOR)
    assert answer.status_code == 400 and answer.json()["details"]["fields"] == ["password"]


def test_writes_need_the_request_header(client):
    headers = {k: v for k, v in DIRECTOR.items() if k != "X-Requested-With"}
    client.headers.pop("X-Requested-With")
    answer = client.post("/accounts", json=new("office", "o@example.test"), headers=headers)
    assert answer.status_code == 403


def test_create_director_refuses_another_role(client, db):
    from app.cli.director import create_director

    client.post("/accounts", json=new("office", "o@example.test"), headers=DIRECTOR)
    with pytest.raises(ValueError):
        create_director(db, "o@example.test", "long enough password")
    assert create_director(db, "d@example.test", "long enough password") == "created"
    assert create_director(db, "d@example.test", "another long password") == "reset"
