import pytest

from app.db.models import Preference
from common import testing
from tests.integration.test_notifications import deliver, family, files

pytestmark = pytest.mark.integration

TEXT = {
    "subject_cs": "Koncert",
    "body_cs": "Zveme vás",
    "subject_en": "Concert",
    "body_en": "You are invited",
}


@pytest.mark.parametrize("audience", ["teacher", "course", "school"])
def test_exactly_one_email_per_family(client, app, db, outbox, monkeypatch, audience):
    czech, english, off = family(db), family(db, "en"), family(db)
    with db.transaction() as session:
        session.add(Preference(family_id=off, topic="announcement", on=False))
    asked = []

    def answer(service, name, data, **_):
        asked.append((service, name, data["audience"]))
        return {"family_ids": [czech, english, off, czech]}

    monkeypatch.setattr(app.state.bus, "request", answer)
    office = testing.headers("office")
    body = TEXT | {"audience": audience}
    if audience != "school":
        body["audience_id"] = "00000000-0000-0000-0000-000000000001"
    preview = client.post("/announcements/preview", json=body, headers=office)
    assert preview.json() == {"families": 3, "skipped": 1}
    assert client.post("/announcements", json=body, headers=office).status_code == 201
    deliver(db, outbox)
    # One email per family, addressed to its first contact and copied to the second.
    assert len(files(outbox, "email")) == 2
    assert asked[0] == ("school", "audience", audience)
    texts = [f.read_text() for f in files(outbox, "email")]
    assert sum("Zveme" in t for t in texts) == 1 and sum("invited" in t for t in texts) == 1


def test_both_languages_are_required(client):
    body = TEXT | {"audience": "school", "body_en": ""}
    answer = client.post("/announcements", json=body, headers=testing.headers("office"))
    assert answer.status_code == 400
