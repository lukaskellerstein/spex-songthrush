"""The office writes to many families: who gets it, once each, in their language."""

import threading
import time
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select, text

from app.models import BulkEmail
from songthrush_common import clock
from songthrush_common.db import advisory_xact_lock

from .conftest import ok, refused, uid

NOVAK, SVOBODA, VIOLIN, PIANO = uid(501), uid(502), uid(601), uid(602)


@pytest.fixture
def school(world):
    """Teacher Novák has families 1, 2 (two children) and 3 (English); Svobodová family 4.
    Families 5 (term over), 6 (ended), 7 (left) are nobody's now."""
    world.teacher(501, "Petr Novák")
    world.teacher(502, "Alena Svobodová")
    world.teacher(503, "Bez žáků")
    for number in range(1, 8):
        world.family(number, language="en" if number == 3 else "cs")
    world.enrolment(1, uid(1))
    world.enrolment(2, uid(2))
    world.enrolment(3, uid(2), course_id=PIANO, course_name_cs="Klavír 30 min")
    world.enrolment(4, uid(3))
    world.enrolment(5, uid(4), teacher_id=SVOBODA, course_id=PIANO,
                    course_name_cs="Klavír 30 min")
    world.enrolment(6, uid(5), term_end="2026-12-02", course_id=uid(603))
    world.enrolment(7, uid(6), status="ended")
    world.enrolment(8, uid(7))
    world.family(7, status="left")
    return world


def message(to="teacher", target_id=NOVAK, **changes):
    return {
        "id": str(uuid.uuid4()),
        "to": to,
        "target_id": target_id,
        "subject_cs": "Zítra zavřeno",
        "body_cs": "Dobrý den,\n\nzítra je zavřeno.",
        "subject_en": "Closed tomorrow",
        "body_en": "Hello,\n\nwe are closed tomorrow.",
        **changes,
    }


def preview(world, to, target_id=None):
    return ok(world.office("POST", "/bulk/preview", json={"to": to, "target_id": target_id}))


def switch_off(world, family):
    chosen = ok(world.parent(family, "GET", "/family/preferences"))
    chosen["email"]["announcement"] = False
    ok(world.parent(family, "PUT", "/family/preferences", json=chosen))


def addresses(world):
    return [m["To"].addresses[0].addr_spec for m in world.emails()]


def test_targets_are_those_with_current_students(school):
    assert ok(school.office("GET", "/bulk/targets")) == {
        "teachers": [
            {"id": SVOBODA, "name": "Alena Svobodová"},
            {"id": NOVAK, "name": "Petr Novák"},
        ],
        "courses": [
            {"id": VIOLIN, "name": "Housle 45 min"},
            {"id": PIANO, "name": "Klavír 30 min"},
        ],
        "instruments": [],
    }


@pytest.mark.parametrize(
    "to,target,counts",
    [
        ("school", None, (4, 1)),
        ("teacher", NOVAK, (3, 1)),
        ("teacher", SVOBODA, (1, 0)),
        ("course", VIOLIN, (2 + 1, 1)),
        ("course", PIANO, (2, 0)),
        ("teacher", uid(999), (0, 0)),
        ("course", uid(603), (0, 0)),
        ("teacher", None, (0, 0)),
        ("course", None, (0, 0)),
    ],
)
def test_the_preview_counts_each_family_once(school, to, target, counts):
    recipients, english = counts
    assert preview(school, to, target) == {
        "recipients": recipients,
        "english": english,
        "opted_out": 0,
    }


def test_a_term_ending_today_still_counts(school):
    school.enrolment(9, uid(5), term_end="2026-12-03", course_id=uid(603))
    assert preview(school, "course", uid(603))["recipients"] == 1


def test_older_projections_change_nothing(school):
    school.versions[uid(1001)] = 0
    school.enrolment(1, uid(1), status="ended")  # version 1 again
    school.versions[NOVAK] = 0
    school.teacher(501, "Starý název")
    assert preview(school, "teacher", NOVAK)["recipients"] == 3
    names = [t["name"] for t in ok(school.office("GET", "/bulk/targets"))["teachers"]]
    assert "Petr Novák" in names


def test_other_staff_accounts_are_not_teachers(school):
    school.teacher(504, "Kancelář", role="office")
    school.enrolment(9, uid(1), teacher_id=uid(504))
    names = [t["name"] for t in ok(school.office("GET", "/bulk/targets"))["teachers"]]
    assert "Kancelář" not in names


def test_each_family_gets_one_email_in_its_language(school):
    assert ok(school.office("POST", "/bulk", json=message())) == {"recipients": 3}
    school.send()
    assert addresses(school) == ["rodic1@home.test", "rodic2@home.test", "rodic3@home.test"]
    first, _, english = school.emails()
    assert first["Subject"] == "Zítra zavřeno"
    assert first.get_content() == (
        "Dobrý den,\n\nzítra je zavřeno.\n\n"
        "Nastavení zpráv: http://localhost:8080/family/messages\n"
    )
    assert english["Subject"] == "Closed tomorrow"
    assert english.get_content() == (
        "Hello,\n\nwe are closed tomorrow.\n\n"
        "Message settings: http://localhost:8080/family/messages\n"
    )


def test_families_that_switched_announcements_off_are_skipped(school):
    switch_off(school, uid(3))  # the only English reader
    assert preview(school, "teacher", NOVAK) == {
        "recipients": 2,
        "english": 0,
        "opted_out": 1,
    }
    body = message(subject_en=None, body_en=None)
    assert ok(school.office("POST", "/bulk", json=body)) == {"recipients": 2}
    school.send()
    assert addresses(school) == ["rodic1@home.test", "rodic2@home.test"]


@pytest.mark.parametrize(
    "missing", [{"subject_en": None, "body_en": None}, {"subject_en": "  "}, {"body_en": ""}]
)
def test_english_readers_need_the_english_text(school, missing):
    body = message(**missing)
    refused(school.office("POST", "/bulk", json=body), 422, "english_text_missing")
    assert school.messages() == []
    # Nothing was remembered: the same id goes once completed.
    ok(school.office("POST", "/bulk", json=message(id=body["id"])))
    assert len(school.messages()) == 3


@pytest.mark.parametrize(
    "to,target", [("teacher", uid(999)), ("teacher", None), ("course", uid(603))]
)
def test_nobody_to_write_to(school, to, target):
    refused(school.office("POST", "/bulk", json=message(to, target)), 409, "no_recipients")
    assert school.messages() == []


def test_everybody_having_opted_out_is_nobody(school):
    switch_off(school, uid(4))
    body = message("teacher", SVOBODA)
    refused(school.office("POST", "/bulk", json=body), 409, "no_recipients")


@pytest.mark.parametrize(
    "changes",
    [
        {"subject_cs": "  "},
        {"body_cs": ""},
        {"subject_cs": "x" * 201},
        {"body_cs": "x" * 10001},
        {"subject_en": "x" * 201},
        {"body_en": "x" * 10001},
        {"body_cs": "a\u0000b"},
        {"to": "building"},
        {"id": "1"},
    ],
)
def test_invalid_input(school, changes):
    response = school.office("POST", "/bulk", json=message(**changes))
    refused(response, 422, "invalid_request")


def test_the_longest_texts_are_accepted_and_a_subject_is_one_line(school):
    body = message(subject_cs="a\r\nBcc: spy@evil.test", body_cs="x" * 10000)
    ok(school.office("POST", "/bulk", json=body))
    school.send()
    assert school.emails()[0]["Subject"] == "a Bcc: spy@evil.test"
    assert school.emails()[0]["Bcc"] is None


def test_the_same_id_again_answers_the_same_and_adds_nothing(school):
    body = message()
    first = ok(school.office("POST", "/bulk", json=body))
    school.send()
    files = school.files()
    school.family(8)
    school.enrolment(9, uid(8))
    clock.advance(timedelta(minutes=5))
    assert ok(school.office("POST", "/bulk", json=body)) == first
    school.send()
    assert school.files() == files and len(school.messages()) == 3


def test_the_same_id_concurrently_is_sent_once(school):
    body = message()
    answers = []
    senders = [
        threading.Thread(target=lambda: answers.append(school.office("POST", "/bulk", json=body)))
        for _ in range(2)
    ]
    waiting = text(
        "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND NOT granted"
    )
    # Hold the lock until both requests wait for it, so that they really run side by side.
    with school.db.session() as holder:
        advisory_xact_lock(holder, f"messages:bulk:{body['id']}")
        for sender in senders:
            sender.start()
        deadline = time.monotonic() + 20
        while True:
            with school.db.session() as watcher:
                if watcher.scalar(waiting) == 2:
                    break
            assert time.monotonic() < deadline, "the requests did not both reach the lock"
            time.sleep(0.05)
    for sender in senders:
        sender.join(timeout=20)
    assert [ok(answer) for answer in answers] == [{"recipients": 3}] * 2
    with school.db.session() as session:
        assert len(session.scalars(select(BulkEmail)).all()) == 1
    assert len(school.messages()) == 3
