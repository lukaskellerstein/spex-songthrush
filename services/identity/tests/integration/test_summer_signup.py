"""A new parent books a summer place with one emailed link."""

import uuid

import pytest
from sqlalchemy import select

from app.db.models import Account, shared
from app.events import families, summer
from common import testing
from common.web import ApiError
from tests.helpers import make_parent
from tests.integration.test_sign_in import token_from

pytestmark = pytest.mark.integration

EMAIL = "novy@example.test"


def signup(db, email=EMAIL) -> None:
    handler = summer.submitted("http://example.test")
    data = {"signup_id": str(uuid.uuid4()), "email": email, "language": "en"}
    testing.deliver(db, shared, handler, "summer_signup_submitted", data)


def school(client, monkeypatch, family: str, email=EMAIL):
    def answer(service, name, data):
        assert (service, name) == ("school", "confirm_signup")
        return {
            "family_id": family,
            "email": email,
            "name": "Nový",
            "language": "en",
            "course_id": "c1",
        }

    monkeypatch.setattr(client.app.state.bus, "request", answer)


def use(client, token):
    return client.post("/sign-in/link/use", json={"token": token})


def accounts(db):
    with db.transaction() as session:
        return [str(a.family_id) for a in session.scalars(select(Account))]


def test_one_link_makes_the_account_and_signs_in_once(client, db, monkeypatch):
    signup(db)
    token = token_from(db)
    family = str(uuid.uuid4())
    school(client, monkeypatch, family)
    answer = use(client, token)
    assert answer.status_code == 200, answer.text
    assert (answer.json()["family_id"], answer.json()["summer_course_id"]) == (family, "c1")
    assert "songthrush_session" in answer.cookies
    # The family event that follows finds the account already there.
    data = {"family_id": family, "language": "en", "contacts": [{"email": EMAIL, "name": "Nový"}]}
    testing.deliver(db, shared, families.family_changed, "family_changed", data)
    assert accounts(db) == [family]
    client.cookies.clear()
    assert use(client, token).status_code == 401


def test_a_parent_the_school_knows_is_signed_in_to_that_account(client, db, monkeypatch):
    family = make_parent(db, EMAIL)
    signup(db)
    school(client, monkeypatch, family)
    assert use(client, token_from(db)).json()["family_id"] == family
    assert accounts(db) == [family]


def test_the_link_survives_a_school_that_does_not_answer(client, db, monkeypatch):
    signup(db)
    token = token_from(db)

    def silent(*args):
        raise ApiError(503, "service_unavailable")

    monkeypatch.setattr(client.app.state.bus, "request", silent)
    assert use(client, token).status_code == 503
    school(client, monkeypatch, str(uuid.uuid4()))
    assert use(client, token).status_code == 200


def test_a_disabled_account_stays_out(client, db, monkeypatch):
    family = make_parent(db, EMAIL)
    with db.transaction() as session:
        session.scalar(select(Account)).disabled = True
    signup(db)
    school(client, monkeypatch, family)
    assert use(client, token_from(db)).status_code == 401
