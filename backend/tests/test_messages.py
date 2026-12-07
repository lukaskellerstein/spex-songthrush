from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from st_common import clock, events
from st_common.db import Database
from st_messages import main, models, service


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setenv("OUTBOX_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture
def app(pg_url, box):
    clock.freeze(datetime(2026, 9, 1, 8))
    yield main.create(Database.fresh(pg_url("messages"), models.Base))
    clock.freeze(None)


class Bus:
    def __init__(self, app):
        self.app, self.n = app, 0

    def __call__(self, type_, payload, id=None):
        self.n += 1
        events.dispatch(self.app.state.db, self.app.state.handlers, id or f"e{self.n}", type_, payload)
        service.deliver(self.app.state.db)


def family(bus, id="f1", language="cs", phone="+420777"):
    bus("family.saved", {"id": id, "name": f"Rodina {id}", "email": f"{id}@example.com", "phone": phone,
                         "language": language})


def files(box, kind):
    return sorted(p.read_text() for p in (box / kind).glob("*")) if (box / kind).exists() else []


def client(app, role, family_id=""):
    return TestClient(app, headers={"x-user-id": "u", "x-role": role, "x-family-id": family_id})


CANCEL = {"family_id": "f1", "student_name": "Eliska", "date": "2026-09-01", "time": "15:00", "teacher_name": "Anna",
          "course_cs": "Klavír", "course_en": "Piano", "by": "teacher", "same_day": True}


def test_a_same_day_cancellation_sends_email_and_text_once(app, box):
    bus = Bus(app)
    family(bus)
    bus("lesson.cancelled", CANCEL, id="x")
    bus("lesson.cancelled", CANCEL, id="x")
    (mail,), (sms,) = files(box, "email"), files(box, "sms")
    assert "To: f1@example.com" in mail and "zrušen" in mail and "1. 9. 2026" in mail and "+420777" in sms


def test_no_text_message_for_a_later_day(app, box):
    bus = Bus(app)
    family(bus)
    bus("lesson.cancelled", {**CANCEL, "same_day": False, "date": "2026-09-08"})
    assert len(files(box, "email")) == 1 and files(box, "sms") == []


def test_parents_choose_but_invoices_and_reminders_always_go(app, box):
    bus = Bus(app)
    family(bus, language="en")
    me = client(app, "parent", "f1")
    off = {k: False for k in me.get("/api/messages/me/preferences").json()}
    assert "invoice" not in off and "reminder" not in off
    assert me.put("/api/messages/me/preferences", json={**off, "invoice": False}).status_code == 200
    bus("lesson.cancelled", CANCEL)
    assert files(box, "email") == [] and files(box, "sms") == []
    invoice = {"family_id": "f1", "email": "f1@example.com", "language": "en", "number": "2026-0001",
               "total": 7800, "due": "2026-09-15", "vs": "20260001"}
    bus("invoice.sent", invoice)
    bus("invoice.reminder", invoice)
    mails = files(box, "email")
    assert len(mails) == 2 and all("20260001" in m and "7 800 CZK" in m for m in mails)


def test_the_sign_in_link_is_sent_and_not_kept(app, box):
    bus = Bus(app)
    bus("signin.link_requested", {"family_id": "f1", "email": "f1@example.com", "language": "cs",
                                  "link": "http://x/signin/SECRET"})
    assert "SECRET" in files(box, "email")[0]
    assert "SECRET" not in client(app, "office").get("/api/messages/log").text
    with app.state.db.session() as s:
        assert all("SECRET" not in m.body for m in s.query(models.Message))


def enrolment(bus, id, family_id, teacher="anna", course="piano", status="active", term="t1"):
    bus("enrolment.saved", {"id": id, "family_id": family_id, "teacher_id": teacher, "course_id": course,
                            "status": status, "term_id": term})


def test_one_email_to_a_teachers_a_courses_or_the_whole_school(app, box):
    bus = Bus(app)
    bus("year.saved", {"id": "y", "name": "n", "terms": [
        {"id": "old", "number": 1, "starts": "2025-09-01", "ends": "2026-01-31"},
        {"id": "t1", "number": 1, "starts": "2026-09-01", "ends": "2027-01-31"}]})
    for f, lang in (("f1", "cs"), ("f2", "en"), ("f3", "cs")):
        family(bus, f, lang)
    enrolment(bus, "1", "f1")
    enrolment(bus, "2", "f2", teacher="boris")
    enrolment(bus, "3", "f2")
    enrolment(bus, "4", "f3", term="old")
    office = client(app, "office")
    text = {"subject_cs": "Zpráva", "body_cs": "Ahoj", "subject_en": "News", "body_en": "Hello"}
    for audience, expected in (({"audience": "teacher", "id": "boris"}, 1),
                               ({"audience": "course", "id": "piano"}, 2), ({"audience": "school"}, 2)):
        assert office.post("/api/messages/bulk", json={**text, **audience}).json() == {"families": expected}
    service.deliver(app.state.db)
    mails = files(box, "email")
    assert len(mails) == 5 and sum("Hello" in m for m in mails) == 3
    assert client(app, "teacher").post("/api/messages/bulk", json={**text, "audience": "school"}).status_code == 403


def test_erasure_removes_the_log_and_the_files(app, box):
    bus = Bus(app)
    family(bus)
    bus("lesson.cancelled", CANCEL)
    bus("family.erased", {"id": "f1"})
    assert files(box, "email") == [] and files(box, "sms") == []


def test_re_enrolment_and_lapse_emails(app, box):
    bus = Bus(app)
    family(bus, language="en")
    values = {"family_id": "f1", "student_name": "Eliska", "course_cs": "Klavír", "course_en": "Piano",
              "teacher_name": "Anna", "weekday": 1, "time": "15:00", "date": "2027-01-15"}
    bus("reenrolment.asked", values)
    bus("place.lapsed", values)
    mails = files(box, "email")
    assert len(mails) == 2 and any("15 January 2027" in m for m in mails) and all("Eliska" in m for m in mails)


def test_a_held_place_is_explained_even_when_offers_are_switched_off(app, box):
    bus = Bus(app)
    family(bus, language="en")
    with app.state.db.session() as s:
        service.set_preferences(s, "f1", {"place_offered": False})
    bus("reenrolment.held", {"family_id": "f1", "student_name": "Eliska", "course_cs": "Klavír",
                             "course_en": "Piano", "teacher_name": "Anna", "weekday": 1, "time": "15:00",
                             "date": "2027-01-15"})
    [mail] = files(box, "email")
    assert "Eliska" in mail and "15 January 2027" in mail and "unpaid" in mail
