"""The pure rules: choices, expiry, formats, recipients."""

import uuid
from datetime import UTC, date, datetime, timedelta

import pytest

from app import rules
from songthrush_common.consumer import retry_delay

A, B, C = (uuid.UUID(int=n) for n in (1, 2, 3))


def test_only_the_listed_kinds_can_be_switched_off():
    everything = {
        (channel, kind)
        for channel in ("email", "sms")
        for kind in ("place_offer", "lesson_cancellation", "makeup_booking", "announcement",
                     "invoice", "reminder", "signin_link", "trial_invitation", "lesson_moved")
    }
    stopped = {key for key in everything if not rules.wanted(*key, everything)}
    assert stopped == {
        ("email", "place_offer"),
        ("email", "lesson_cancellation"),
        ("email", "makeup_booking"),
        ("email", "announcement"),
        ("email", "trial_invitation"),
        ("email", "lesson_moved"),
        ("sms", "lesson_cancellation"),
    }
    assert all(rules.wanted(*key, set()) for key in everything)


def test_choices_round_trip():
    off = {("email", "announcement"), ("sms", "lesson_cancellation")}
    assert rules.switched_off_in(rules.choices(off)) == off
    assert rules.switched_off_in(rules.choices(set())) == set()


def test_expiry():
    moment = datetime(2026, 12, 3, 10, tzinfo=UTC)
    assert not rules.expired(None, moment)
    assert not rules.expired(moment + timedelta(seconds=1), moment)
    assert rules.expired(moment, moment)


def test_the_wait_grows_to_a_minute():
    assert [retry_delay(n) for n in (1, 2, 3, 4, 7, 100)] == [1, 2, 4, 8, 60, 60]


@pytest.mark.parametrize(
    "amount,cs,en",
    [
        (0, "0 Kč", "0 CZK"),
        (7800, "7 800 Kč", "7,800 CZK"),
        (-1234567, "−1 234 567 Kč", "−1,234,567 CZK"),
        ("15500.00", "15 500 Kč", "15,500 CZK"),
        ("7699.50", "7 699,50 Kč", "7,699.50 CZK"),
        ("-0.50", "−0,50 Kč", "−0.50 CZK"),
    ],
)
def test_money(amount, cs, en):
    assert (rules.money(amount, "cs"), rules.money(amount, "en")) == (cs, en)


def test_dates():
    assert rules.day_text(date(2027, 1, 5)) == "5. 1. 2027"


def test_current_students_and_whom_to_write_to():
    today = date(2026, 12, 3)
    teacher, other, violin, piano = (uuid.UUID(int=n) for n in (11, 12, 21, 22))

    def enrolled(family, t=teacher, course=violin, end=date(2027, 1, 31), status="active"):
        return rules.Enrolled(family, t, course, end, status)

    gone, unknown, ended, over = (uuid.UUID(int=n) for n in (4, 5, 6, 7))
    everything = [
        enrolled(B),
        enrolled(A),
        enrolled(A, course=piano),
        enrolled(C, t=other, course=piano, end=today),
        enrolled(gone),
        enrolled(unknown),
        enrolled(ended, status="ended"),
        enrolled(over, end=today - timedelta(days=1)),
    ]
    statuses = {A: "active", B: "active", C: "active", gone: "left", ended: "active",
                over: "active"}
    current = rules.current_enrolments(everything, statuses, today)
    assert rules.targeted(current, "school", None) == [A, B, C]
    assert rules.targeted(current, "teacher", teacher) == [A, B]
    assert rules.targeted(current, "course", piano) == [A, C]
    assert rules.targeted(current, "teacher", None) == []
    assert rules.targeted(current, "course", teacher) == []


@pytest.mark.parametrize("language", ["cs", "en", "de"])
def test_every_text_exists_for_every_language(language):
    moment = datetime(2026, 12, 7, 14, tzinfo=UTC)
    pupils = [("E", "x")]
    common = {"room": "r", "building": "b", "url": "http://x.test/family"}
    pay = {"variable_symbol": "1", "account_name": "S", "account_number": "1/0100",
           "due_date": date(2026, 12, 17), "url": "http://x.test/family"}
    emails = [
        rules.signin_link_email(language, "N", "http://x.test/l", moment),
        rules.trial_email(language, "N", student_name="E", course_name="x", teacher_name="y",
                          starts_at=moment, minutes=45, **common),
        rules.place_offer_email(language, "N", student_name="E", course_name="x",
                                teacher_name="y", weekday=6, time="15:00",
                                start_date=date(2027, 2, 1), **common),
        rules.cancellation_email(language, "N", pupils=pupils, teacher_name="y",
                                 starts_at=moment, url="http://x.test/family"),
        rules.moved_email(language, "N", pupils=pupils, old_starts_at=moment,
                          new_starts_at=moment, **common),
        rules.makeup_email(language, "N", student_name="E", teacher_name="y",
                           starts_at=moment, **common),
        rules.invoice_email(language, "N", number="1", term_name="t", lines=[], total=0,
                            **pay),
        rules.reminder_email(language, "N", number="1", total=1, outstanding="1.00", **pay),
    ]
    for subject, body in emails:
        assert subject and "{" not in subject + body
        assert body.endswith("Songthrush\n") and "http://x.test" in body
        assert body.startswith("Hello N," if language == "en" else "Dobrý den, N,")
    sms = rules.cancellation_sms(language, pupils=pupils, teacher_name="y", starts_at=moment)
    assert sms.startswith("Songthrush: the lesson" if language == "en" else "Songthrush: lekce")
    assert "\n" not in sms
    assert rules.bulk_email(language, "a\r\nb\r\n", "http://x.test/m").startswith("a\nb\n\n")
