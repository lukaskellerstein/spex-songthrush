from datetime import timedelta

import pytest

from app.db.models import shared
from app.events import families
from common import auth, clock, testing
from tests.helpers import make_parent

pytestmark = pytest.mark.integration


def token_from(db) -> str:
    return testing.published(db, shared, "signin_link_requested")[-1]["link"].split("token=")[1]


def move_clock(monkeypatch, delta: timedelta) -> None:
    real = clock.now
    monkeypatch.setattr(clock, "now", lambda: real() + delta)


def test_link_signs_in_once(client, db):
    family = make_parent(db)
    assert client.post("/sign-in/link", json={"email": "Rodic@Example.test"}).status_code == 202
    token = token_from(db)
    first = client.post("/sign-in/link/use", json={"token": token})
    assert first.status_code == 200 and first.json()["family_id"] == family
    client.cookies.clear()
    assert client.post("/sign-in/link/use", json={"token": token}).status_code == 401


def test_link_expires_after_15_minutes(client, db, monkeypatch):
    make_parent(db)
    client.post("/sign-in/link", json={"email": "rodic@example.test"})
    token = token_from(db)
    move_clock(monkeypatch, timedelta(minutes=15, seconds=1))
    assert client.post("/sign-in/link/use", json={"token": token}).status_code == 401


def test_unknown_address_gets_the_same_answer(client, db):
    answer = client.post("/sign-in/link", json={"email": "nobody@example.test"})
    assert answer.status_code == 202 and answer.json() == {"accepted": True}
    assert testing.published(db, shared) == []


def staff(db, client, email="kancelar@example.test"):
    from app.cli.director import create_director

    create_director(db, email, "correct horse battery")
    return email


def test_wrong_passwords_are_delayed(client, db, monkeypatch):
    email = staff(db, client)
    wrong = {"email": email, "password": "wrong password"}
    for _ in range(5):
        assert client.post("/sign-in/password", json=wrong).status_code == 401
    right = {"email": email, "password": "correct horse battery"}
    assert client.post("/sign-in/password", json=right).status_code == 429
    move_clock(monkeypatch, timedelta(seconds=31))
    assert client.post("/sign-in/password", json=right).status_code == 200


def authorize(client):
    return client.get("/internal/authorize").headers.get(auth.HEADER)


def test_authorize_gives_a_signed_identity_and_disabling_ends_it_at_once(client, db):
    from app.db.models import Account

    email = staff(db, client)
    assert authorize(client) is None
    client.post("/sign-in/password", json={"email": email, "password": "correct horse battery"})
    token = authorize(client)
    assert token and auth.verify(token, testing.KEY.public_key()).role == "director"
    with db.transaction() as session:
        session.query(Account).update({"disabled": True})
    assert authorize(client) is None


def test_removed_contact_loses_access(client, db):
    family = make_parent(db)
    client.post("/sign-in/link", json={"email": "rodic@example.test"})
    client.post("/sign-in/link/use", json={"token": token_from(db)})
    assert authorize(client)
    testing.deliver(
        db,
        shared,
        families.family_changed,
        "family_changed",
        {"family_id": family, "language": "cs", "contacts": []},
    )
    assert authorize(client) is None
