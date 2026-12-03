from datetime import timedelta

import pytest
from sqlalchemy import select, text

from app.db.models import Application, Student, shared
from app.jobs import erasure
from common import clock, testing
from common.web import ApiError
from tests.school import OFFICE, School

pytestmark = pytest.mark.integration

NOTHING_OWED = {"owed": "0", "credit": 0}


def a_family(client, school) -> tuple[str, str]:
    contact = {"name": "Jana Tajná", "email": "tajna@example.test", "phone": "+420111222333"}
    family = school.post("/families", contacts=[contact])["id"]
    student = school.post(
        "/students", family_id=family, name="Eliška Tajná", birth_date="2018-05-05"
    )["id"]
    school.post("/enrolments", **school.lesson_request(student))
    return family, student


def everything(db) -> str:
    """Every row of every table but the queue of events, which empties after a week."""
    with db.transaction() as session:
        tables = session.scalars(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        ).all()
        return "".join(
            str(session.execute(text(f'SELECT * FROM "{t}"')).all())
            for t in tables
            if t != "outbox_event"
        )


def test_download_asks_every_service_and_fails_whole(client, app, db, monkeypatch):
    school = School(client)
    family, _ = a_family(client, school)
    parent = testing.headers("parent", family_id=family)
    asked = []

    def answer(service, name, data, **_):
        asked.append((service, name, data["family_id"]))
        return {"from": service}

    monkeypatch.setattr(app.state.bus, "request", answer)
    found = client.get("/my/export", headers=parent)
    assert found.headers["content-disposition"].startswith("attachment")
    body = found.json()
    assert set(body) == {"school", "identity", "billing", "messages"}
    assert "Eliška Tajná" in found.text and len(body["school"]["lessons"]) > 0
    assert asked == [(s, "export_family", family) for s in ("identity", "billing", "messages")]

    def silent(service, name, data, **_):
        if service == "billing":
            raise ApiError(503, "service_unavailable", service=service)
        return {}

    monkeypatch.setattr(app.state.bus, "request", silent)
    assert client.get("/my/export", headers=parent).status_code == 503


def test_erased_after_one_year_not_a_day_earlier_and_not_while_money_is_owed(
    client, db, monkeypatch
):
    school = School(client)
    family, student = a_family(client, school)
    left = clock.today()
    school.post(f"/families/{family}/leave", expect=200, left_on=str(left))
    assert school.lessons() == []
    real = clock.now

    def after(days: int) -> None:
        monkeypatch.setattr(clock, "now", lambda: real() + timedelta(days=days))

    after(364)
    assert erasure.run(db, lambda _: NOTHING_OWED) == 0
    after(365)
    assert erasure.run(db, lambda _: {"owed": "0", "credit": 5}) == 0
    assert erasure.run(db, lambda _: {"owed": "7800", "credit": 0}) == 0
    assert "tajna@example.test" in everything(db)
    assert erasure.run(db, lambda _: NOTHING_OWED) == 1
    assert erasure.run(db, lambda _: NOTHING_OWED) == 0
    left_over = everything(db)
    for secret in ("Tajná", "tajna@example.test", "+420111222333"):
        assert secret not in left_over
    assert testing.published(db, shared, "family_erased") == [{"family_id": family}]
    with db.transaction() as session:
        assert session.get(Student, student).name == erasure.GONE


def test_unsuccessful_applications_go_a_year_after_closing(client, db, monkeypatch):
    school = School(client)
    body = {
        "child_name": "Žadatel",
        "birth_date": "2018-01-01",
        "contact_name": "Rodič",
        "email": "zadatel@example.test",
        "language": "cs",
        "course_id": school.course,
        "preferred_times": "pondělí",
    }
    sent = client.post("/public/applications", json=body, headers={"X-Requested-With": "t"})
    assert sent.is_success, sent.text
    with db.transaction() as session:
        application = session.scalar(select(Application))
        application.state, application.closed_at = "withdrawn", clock.now()
    real = clock.now
    for days, left in ((364, 1), (365, 0)):
        monkeypatch.setattr(clock, "now", lambda days=days: real() + timedelta(days=days))
        erasure.run(db, lambda _: NOTHING_OWED)
        with db.transaction() as session:
            assert len(session.scalars(select(Application)).all()) == left


def test_photo_consent_is_no_until_said_otherwise(client, db):
    school = School(client)
    family, student = a_family(client, school)
    parent = testing.headers("parent", family_id=family)
    assert (
        client.get(f"/families/{family}", headers=parent).json()["students"][0]["photo_consent"]
        is False
    )
    url = f"/students/{student}/photo-consent"
    assert client.put(url, json={"consent": True}, headers=parent).json()["photo_consent"] is True
    stranger = testing.headers("parent", family_id=school.student()[1])
    assert client.put(url, json={"consent": False}, headers=stranger).status_code == 404
    assert client.put(url, json={"consent": False}, headers=OFFICE).is_success


def test_families_with_money_outstanding_are_listed_for_the_office(client, app, db, monkeypatch):
    school = School(client)
    family, _ = a_family(client, school)
    school.post(f"/families/{family}/leave", expect=200, left_on=str(clock.today()))
    real = clock.now
    monkeypatch.setattr(clock, "now", lambda: real() + timedelta(days=365))
    monkeypatch.setattr(app.state.bus, "request", lambda *a, **k: {"owed": "0", "credit": 351})
    held = client.get("/erasure/held", headers=testing.headers("office")).json()
    assert [(f["id"], f["credit"]) for f in held] == [(family, 351)]
