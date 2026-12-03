from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from st_common import clock, events
from st_common.db import Database
from st_identity import main, models, service


@pytest.fixture
def db(pg_url):
    clock.freeze(datetime(2026, 9, 1, 10, 0))
    yield Database.fresh(pg_url("identity"), models.Base)
    clock.freeze(None)


@pytest.fixture
def app(db):
    return main.create(db)


def client(app):
    return TestClient(app)


def emitted(db, type_):
    with db.session() as s:
        return [e.payload for e in s.scalars(select(events.Outbox).order_by(events.Outbox.id)) if e.type == type_]


def deliver(app, type_, payload, event_id):
    events.dispatch(app.state.db, app.state.handlers, event_id, type_, payload)


def director(app, db):
    with db.session() as s:
        service.create_director(s, "Boss@Example.com", "Boss", "correct horse")
    c = client(app)
    assert c.post("/api/identity/login", json={"email": "boss@example.com", "password": "correct horse"}).status_code == 200
    return c


FAMILY = {"id": "fam-1", "name": "Novakova Jana", "email": "jana@example.com", "phone": "1", "language": "cs"}


def link_token(db):
    return emitted(db, "signin.link_requested")[-1]["link"].rsplit("/", 1)[1]


def test_director_signs_in_and_the_gateway_learns_the_role(app, db):
    c = director(app, db)
    r = c.get("/internal/session")
    assert r.status_code == 200 and r.headers["x-role"] == "director" and r.headers["x-user-id"]
    anonymous = client(app).get("/internal/session")
    assert anonymous.status_code == 200 and anonymous.headers.get("x-role", "") == ""


def test_five_wrong_passwords_lock_the_account_for_a_while(app, db):
    director(app, db)
    c = client(app)
    for _ in range(5):
        assert c.post("/api/identity/login", json={"email": "boss@example.com", "password": "nope"}).status_code == 401
    good = {"email": "boss@example.com", "password": "correct horse"}
    assert c.post("/api/identity/login", json=good).json()["code"] == "too_many_attempts"
    clock.freeze(clock.now() + timedelta(minutes=16))
    assert c.post("/api/identity/login", json=good).status_code == 200


def test_parent_signs_in_with_a_link_that_works_once(app, db):
    deliver(app, "family.saved", FAMILY, "e1")
    c = client(app)
    assert c.post("/api/identity/link", json={"email": "JANA@example.com"}).status_code == 200
    token = link_token(db)
    assert c.post("/api/identity/link/consume", json={"token": token}).status_code == 200
    me = c.get("/api/identity/me").json()
    assert (me["role"], me["family_id"]) == ("parent", "fam-1")
    again = client(app).post("/api/identity/link/consume", json={"token": token})
    assert again.json()["code"] == "link_invalid"


def test_link_expires_after_30_minutes(app, db):
    deliver(app, "family.saved", FAMILY, "e1")
    client(app).post("/api/identity/link", json={"email": FAMILY["email"]})
    clock.freeze(clock.now() + timedelta(minutes=31))
    r = client(app).post("/api/identity/link/consume", json={"token": link_token(db)})
    assert r.json()["code"] == "link_invalid"


def test_unknown_email_gets_the_same_answer_and_no_mail(app, db):
    r = client(app).post("/api/identity/link", json={"email": "who@example.com"})
    assert r.status_code == 200 and emitted(db, "signin.link_requested") == []


def test_parent_cannot_use_a_password(app, db):
    deliver(app, "family.saved", FAMILY, "e1")
    r = client(app).post("/api/identity/login", json={"email": FAMILY["email"], "password": "anything at all"})
    assert r.status_code == 401


def test_who_may_make_which_account(app, db):
    boss = director(app, db)
    office = {"email": "o@example.com", "name": "Olga", "role": "office", "password": "password-123"}
    teacher = {"email": "t@example.com", "name": "Tomas", "role": "teacher", "password": "password-123"}
    assert boss.post("/api/identity/accounts", json=office).status_code == 200
    assert boss.post("/api/identity/accounts", json=teacher).status_code == 403
    o = client(app)
    o.post("/api/identity/login", json={"email": "o@example.com", "password": "password-123"})
    assert o.post("/api/identity/accounts", json={**office, "email": "o2@example.com"}).status_code == 403
    assert o.post("/api/identity/accounts", json=teacher).status_code == 200
    assert o.post("/api/identity/accounts", json=teacher).json()["code"] == "email_taken"
    assert emitted(db, "account.saved")[-1]["role"] == "teacher"
    t = client(app)
    t.post("/api/identity/login", json={"email": "t@example.com", "password": "password-123"})
    assert t.post("/api/identity/accounts", json=teacher).status_code == 403


def test_deactivating_an_account_ends_its_sessions(app, db):
    boss = director(app, db)
    made = boss.post("/api/identity/accounts", json={"email": "o@example.com", "name": "O", "role": "office",
                                                     "password": "password-123"}).json()
    o = client(app)
    o.post("/api/identity/login", json={"email": "o@example.com", "password": "password-123"})
    assert boss.patch(f"/api/identity/accounts/{made['id']}", json={"active": False}).status_code == 200
    assert o.get("/api/identity/me").status_code == 401


def test_a_teacher_who_is_also_a_parent_has_both_accounts(app, db):
    boss = director(app, db)
    boss.post("/api/identity/accounts", json={"email": "o@example.com", "name": "O", "role": "office",
                                              "password": "password-123"})
    deliver(app, "family.saved", {**FAMILY, "email": "o@example.com"}, "e1")
    client(app).post("/api/identity/link", json={"email": "o@example.com"})
    c = client(app)
    c.post("/api/identity/link/consume", json={"token": link_token(db)})
    assert c.get("/api/identity/me").json()["role"] == "parent"


def test_erased_family_has_no_account(app, db):
    deliver(app, "family.saved", FAMILY, "e1")
    deliver(app, "family.erased", {"id": "fam-1"}, "e2")
    client(app).post("/api/identity/link", json={"email": FAMILY["email"]})
    assert emitted(db, "signin.link_requested") == []
