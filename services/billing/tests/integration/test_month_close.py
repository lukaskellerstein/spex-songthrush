import uuid

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.db.models import shared
from app.events import catalog
from common import testing
from tests.shop import DIRECTOR

pytestmark = pytest.mark.integration


@pytest.fixture
def app(db):
    from app.main import build
    from common.config import load_settings

    return build(load_settings("billing"), db, start_bus=False, public_key=testing.KEY.public_key())


def test_close_once_download_and_never_change(app, db, monkeypatch):
    from fastapi.testclient import TestClient

    teacher = str(uuid.uuid4())
    office = testing.headers("office")
    answers = iter(
        [
            {"unmarked": [{"teacher": "Eva", "day": "2026-10-05", "start": "15:00"}]},
            {
                "lessons": [
                    {
                        "lesson_id": str(uuid.uuid4()),
                        "teacher_id": teacher,
                        "kind": "individual",
                        "minutes": 45,
                        "day": "2026-10-05",
                    }
                ]
            },
        ]
        * 2
    )
    with TestClient(app) as client:
        monkeypatch.setattr(app.state.bus, "request", lambda *a, **k: next(answers))
        testing.deliver(
            db,
            shared,
            catalog.teacher_changed,
            "teacher_changed",
            {"teacher_id": teacher, "name": "Eva Dvořáková", "active": True},
        )
        url = "/months/2026-10/close"
        refused = client.post(url, headers=office)
        assert refused.json()["code"] == "lessons_unmarked"
        assert client.post(url, headers=office).json()["details"]["teachers"] == ["Eva Dvořáková"]
        rate = {
            "teacher_id": teacher,
            "kind": "individual",
            "per_hour": 400,
            "valid_from": "2026-01-01",
        }
        assert client.post("/pay-rates", json=rate, headers=DIRECTOR).status_code == 201
        next(answers)
        done = client.post(url, headers=office)
        assert done.status_code == 201, done.text
        assert done.json()["lines"][0]["individual_pay"] == 300
        assert client.post(url, headers=office).json()["code"] == "month_already_closed"
        late = rate | {"valid_from": "2026-10-31", "per_hour": 999}
        assert client.post("/pay-rates", json=late, headers=DIRECTOR).status_code == 409
        file = client.get("/months/2026-10/pay.csv", headers=office)
        assert file.content.startswith(b"\xef\xbb\xbf")
        assert "Eva Dvořáková;0.75;300;0.00;0;300" in file.content.decode("utf-8-sig")
    with db.transaction() as session:
        what = set(session.scalars(select(shared.audit.c.what)))
    assert {"month_close", "pay_rate"} <= what
    for statement in ("UPDATE pay_line SET individual_pay = 0", "DELETE FROM month_close"):
        with pytest.raises(DBAPIError), db.transaction() as session:
            session.execute(text(statement))
