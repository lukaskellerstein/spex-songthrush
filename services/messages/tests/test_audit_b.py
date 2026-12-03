"""Audit findings 7, 18, 19, 28 and S1, as messages sees them."""

import uuid
from datetime import timedelta

import pytest

from songthrush_common import clock

from .conftest import ok, refused, uid
from .test_events import LINK, cancelled, invoice, moved, refs, reminder


def body_of(world, event_type, data) -> str:
    world.event(event_type, data)
    world.send()
    return world.emails()[0].get_content()


@pytest.mark.parametrize("language,card_word", [("cs", "kartou"), ("en", "card")])
@pytest.mark.parametrize(
    "event_type,make", [("billing.invoice_issued", invoice), ("billing.reminder_due", reminder)]
)
def test_finding_7_without_cards_the_mail_does_not_offer_them(
    world, language, card_word, event_type, make
):
    family = world.family(language=language)
    body = body_of(world, event_type, make(family, card=False))
    assert card_word not in body
    assert f"{LINK}/family/invoices/{uid(74)}" in body


def test_finding_7_an_event_without_the_card_field_offers_cards(world):
    assert "kartou" in body_of(world, "billing.invoice_issued", invoice(world.family()))


def trial(family):
    return {
        "trial_id": uid(75),
        "family_id": family,
        "student_name": "Eliška",
        "course_name": "Violin",
        "teacher_name": "Petr",
        "starts_at": "2026-12-08T15:00:00+01:00",
        "minutes": 45,
        "room": "r",
        "building": "b",
    }


def test_finding_18_trial_and_moved_lesson_emails_can_be_switched_off(world):
    family = world.family()
    chosen = ok(world.parent(family, "GET", "/family/preferences"))
    assert (chosen["email"]["trial_invitation"], chosen["email"]["lesson_moved"]) == (True, True)
    chosen["email"]["trial_invitation"] = chosen["email"]["lesson_moved"] = False
    ok(world.parent(family, "PUT", "/family/preferences", json=chosen))
    world.event("school.trial_invited", trial(family))
    world.event("school.lesson_moved", moved(refs((family, "Eliška", "x"))))
    assert world.messages() == []


def same_day(world, family):
    # The lesson starts at 15:00; now is 10:00.
    world.event(
        "school.lesson_cancelled", cancelled(refs((family, "E", "x")), same_day=True)
    )


def test_finding_19_no_text_about_a_lesson_that_has_started(world):
    family = world.family()
    clock.set_now(clock.now() + timedelta(hours=5))
    same_day(world, family)
    assert [m.channel for m in world.messages()] == ["email"]


def test_finding_19_a_text_unsent_when_the_lesson_starts_is_given_up(world):
    family = world.family()
    same_day(world, family)
    clock.set_now(clock.now() + timedelta(hours=5))
    world.send()
    statuses = {m.channel: m.status for m in world.messages()}
    assert statuses == {"email": "sent", "sms": "expired"}
    assert world.texts() == []


def pupils(world):
    """Families 1 (two violinists), 2 (cello and a group), 3 (violin, ended)."""
    for number in (1, 2, 3):
        world.family(number)
    world.enrolment(1, uid(1), instrument="violin")
    world.enrolment(2, uid(1), instrument="violin")
    world.enrolment(3, uid(2), instrument="cello", course_id=uid(602))
    world.enrolment(4, uid(2), course_id=uid(603))
    world.enrolment(5, uid(3), instrument="violin", status="ended")


def to_instrument(code, **changes):
    return {
        "id": str(uuid.uuid4()),
        "to": "instrument",
        "instrument": code,
        "subject_cs": "Koncert",
        "body_cs": "Pro houslisty.",
        **changes,
    }


def test_finding_28_the_office_writes_to_all_who_learn_an_instrument(world):
    pupils(world)
    assert ok(world.office("GET", "/bulk/targets"))["instruments"] == ["cello", "violin"]
    target = {"to": "instrument", "instrument": "violin"}
    assert ok(world.office("POST", "/bulk/preview", json=target))["recipients"] == 1
    message = to_instrument("violin")
    assert ok(world.office("POST", "/bulk", json=message)) == {"recipients": 1}
    assert ok(world.office("POST", "/bulk", json=message)) == {"recipients": 1}
    world.send()
    assert [m["To"].addresses[0].addr_spec for m in world.emails()] == ["rodic1@home.test"]


@pytest.mark.parametrize("code", ["piano", None])
def test_finding_28_an_instrument_nobody_learns_has_no_recipients(world, code):
    pupils(world)
    refused(world.office("POST", "/bulk", json=to_instrument(code)), 409, "no_recipients")


def test_s1_the_invoice_mail_names_the_schools_address_and_number_when_set(world):
    data = invoice(
        world.family(), school_address="Školní 1, Brno", school_company_id="12345678"
    )
    body = body_of(world, "billing.invoice_issued", data)
    assert "Adresa školy: Školní 1, Brno\nIČO: 12345678" in body


def test_s1_unset_details_print_nothing(world):
    body = body_of(world, "billing.invoice_issued", invoice(world.family(language="en")))
    assert "School address" not in body and "Company ID" not in body
