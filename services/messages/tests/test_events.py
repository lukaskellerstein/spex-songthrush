"""Every event of the Contract Index becomes the right messages (PRD A21, A22)."""

from datetime import timedelta

import pytest

from app.handlers import ContactMissing
from songthrush_common import clock

from .conftest import uid

LINK = "http://localhost:8080"


def refs(*triples):
    return [
        {"family_id": family, "student_name": student, "course_name": course}
        for family, student, course in triples
    ]


def cancelled(family_refs, same_day=False):
    return {
        "lesson_id": uid(71),
        "families": family_refs,
        "starts_at": "2026-12-03T15:00:00+01:00",
        "teacher_name": "Petr Dvořák",
        "same_day": same_day,
    }


def offered(family):
    return {
        "offer_id": uid(72),
        "family_id": family,
        "student_name": "Eliška",
        "course_name": "Violin 45 min",
        "teacher_name": "Petr Dvořák",
        "weekday": 0,
        "time": "15:00",
        "start_date": "2027-02-01",
        "room": "Malá",
        "building": "Hlavní budova",
    }


def moved(family_refs):
    return {
        "lesson_id": uid(73),
        "families": family_refs,
        "old_starts_at": "2026-12-07T15:00:00+01:00",
        "new_starts_at": "2026-12-09T16:30:00+01:00",
        "room": "Sál",
        "building": "Hlavní budova",
    }


def booked(family):
    return {
        "family_id": family,
        "student_name": "Eliška",
        "teacher_name": "Petr Dvořák",
        "starts_at": "2026-12-10T14:00:00+01:00",
        "room": "Malá",
        "building": "Hlavní budova",
    }


def line(kind, amount, student="Eliška", course="Housle 45 min", date=None):
    return {
        "kind": kind,
        "student_name": student,
        "course_name": course,
        "lesson_date": date,
        "amount": amount,
    }


LINES = [
    line("course", 7800),
    line("discount", -540, course=""),
    line("discount", 40, course=""),
    line("money_back", -410, date="2026-11-02"),
    line("rent", 900, course="Housle 3/4, č. V-01"),
    line("deposit", 2000, course="Housle 3/4, č. V-01"),
]


def invoice(family, **changes):
    return {
        "invoice_id": uid(74),
        "number": "2026-0007",
        "family_id": family,
        "total": 9790,
        "due_date": "2026-12-17",
        "variable_symbol": "20260007",
        "term_name": "2026/27, 2. pololetí",
        "account_name": "Songthrush",
        "account_number": "1000000001/0100",
        "lines": LINES,
        **changes,
    }


def reminder(family, **changes):
    return {
        "invoice_id": uid(74),
        "number": "2026-0007",
        "family_id": family,
        "total": 9790,
        "outstanding": "9729.50",
        "due_date": "2026-11-26",
        "variable_symbol": "20260007",
        "account_name": "Songthrush",
        "account_number": "1000000001/0100",
        **changes,
    }


def events_for(family):
    return [
        ("school.place_offered", offered(family)),
        ("school.lesson_cancelled", cancelled(refs((family, "Eliška", "Housle 45 min")))),
        ("school.lesson_moved", moved(refs((family, "Eliška", "Housle 45 min")))),
        ("school.makeup_booked", booked(family)),
        ("billing.invoice_issued", invoice(family)),
        ("billing.reminder_due", reminder(family)),
    ]


@pytest.mark.parametrize(
    "language,subjects,phrases",
    [
        (
            "cs",
            [
                "Nabídka místa v kurzu",
                "Zrušená lekce 3. 12. 2026",
                "Přesunutá lekce",
                "Náhradní lekce je rezervovaná",
                "Faktura 2026-0007",
                "Připomínka platby: faktura 2026-0007",
            ],
            [
                ["Každý týden: pondělí v 15:00", "Začátek od: 1. 2. 2027", f"{LINK}/family"],
                ["Termín: čtvrtek 3. 12. 2026 v 15:00", "Eliška: Housle 45 min"],
                [
                    "Původní termín: pondělí 7. 12. 2026 v 15:00",
                    "Nový termín: středa 9. 12. 2026 v 16:30",
                    "Místo: Hlavní budova, učebna Sál",
                ],
                ["Termín: čtvrtek 10. 12. 2026 v 14:00", "Učitel: Petr Dvořák"],
                [f"{LINK}/family/invoices/{uid(74)}", "Celkem: 9 790 Kč"],
                ["Zbývá uhradit: 9 729,50 Kč", "Splatnost: 26. 11. 2026"],
            ],
        ),
        (
            "en",
            [
                "We offer you a place",
                "Lesson cancelled on 3. 12. 2026",
                "Lesson moved",
                "Your make-up lesson is booked",
                "Invoice 2026-0007",
                "Payment reminder: invoice 2026-0007",
            ],
            [
                ["Every week: Monday at 15:00", "Starting from: 1. 2. 2027"],
                ["When: Thursday 3. 12. 2026 at 15:00"],
                ["New date: Wednesday 9. 12. 2026 at 16:30", "Where: Hlavní budova, room Sál"],
                ["When: Thursday 10. 12. 2026 at 14:00"],
                ["Total: 9,790 CZK", "Account: 1000000001/0100 (Songthrush)"],
                ["Still to pay: 9,729.50 CZK", "Variable symbol: 20260007"],
            ],
        ),
    ],
)
def test_one_email_per_event_in_the_family_language(world, language, subjects, phrases):
    family = world.family(language=language)
    for event_type, data in events_for(family):
        world.event(event_type, data)
    assert world.files() == []  # queued first
    assert [m.status for m in world.messages()] == ["queued"] * 6
    world.send()
    assert world.files("sms") == []
    by_subject = {str(m["Subject"]): m for m in world.emails()}
    assert sorted(by_subject) == sorted(subjects)
    for subject, expected in zip(subjects, phrases):
        message = by_subject[subject]
        assert message["To"].addresses[0].addr_spec == "rodic1@home.test"
        body = message.get_content()
        for phrase in expected:
            assert phrase in body, (subject, phrase, body)


@pytest.mark.parametrize(
    "event_type,data", events_for(uid(1)), ids=[t for t, _ in events_for(uid(1))]
)
def test_without_the_contact_nothing_is_queued_and_it_is_retried(world, event_type, data):
    with pytest.raises(ContactMissing):
        world.event(event_type, data)
    assert world.messages() == []
    world.family()
    world.event(event_type, data)
    assert len(world.messages()) == 1


@pytest.mark.parametrize("event_type", ["school.lesson_cancelled", "school.lesson_moved"])
def test_one_family_not_yet_known_holds_back_the_whole_event(world, event_type):
    known, unknown = world.family(1), uid(2)
    pupils = refs((known, "A", "x"), (unknown, "B", "x"))
    make = cancelled if event_type == "school.lesson_cancelled" else moved
    with pytest.raises(ContactMissing):
        world.event(event_type, make(pupils))
    assert world.messages() == []
    world.family(2)
    world.event(event_type, make(pupils))
    assert [m.to_address for m in world.messages() if m.channel == "email"] == [
        "rodic1@home.test",
        "rodic2@home.test",
    ]


@pytest.mark.parametrize(
    "language,phrase",
    [
        ("cs", "lekce 3. 12. 2026 v 15:00 je zrušená"),
        ("en", "the lesson on 3. 12. 2026 at 15:00 is cancelled"),
    ],
)
def test_a_same_day_cancellation_adds_a_text_message(world, language, phrase):
    family = world.family(language=language)
    world.event("school.lesson_cancelled",
                cancelled(refs((family, "Eliška", "Housle")), same_day=True))
    world.send()
    assert len(world.files()) == 1
    [text] = world.texts()
    assert text.startswith("To: +420 600 000 001\n\n")
    assert phrase in text and "Eliška: Housle" in text
    assert world.files("sms")[0].suffix == ".txt"


def test_no_phone_means_the_email_only(world):
    family = world.family(phone="  ")
    world.event("school.lesson_cancelled", cancelled(refs((family, "E", "x")), same_day=True))
    world.send()
    assert (len(world.files()), world.texts()) == (1, [])


def test_siblings_in_one_lesson_share_one_email_and_one_text(world):
    family = world.family()
    pupils = refs((family, "Eliška", "Soubor"), (family, "Matěj", "Soubor"))
    world.event("school.lesson_cancelled", cancelled(pupils, same_day=True))
    world.event("school.lesson_moved", moved(pupils))
    world.send()
    assert len(world.files()) == 2
    for message in world.emails():
        body = message.get_content()
        assert "Eliška: Soubor" in body and "Matěj: Soubor" in body
    [text] = world.texts()
    assert "Eliška: Soubor; Matěj: Soubor" in text


def test_the_same_event_again_adds_nothing(world):
    family = world.family()
    sent = [
        world.event("school.lesson_cancelled",
                    cancelled(refs((family, "E", "x")), same_day=True)),
        world.event("billing.invoice_issued", invoice(family)),
    ]
    world.send()
    before = world.files() + world.files("sms")
    assert len(before) == 3
    assert [world.redeliver(message) for message in sent] == [False, False]
    world.forget_inbox()
    assert [world.redeliver(message) for message in sent] == [True, True]
    assert [m.status for m in world.messages()] == ["sent"] * 3
    world.send()
    assert world.files() + world.files("sms") == before


@pytest.mark.parametrize(
    "language,lines",
    [
        (
            "cs",
            [
                "Eliška: Housle 45 min: 7 800 Kč",
                "Eliška: sleva 10 % na kurzy: −540 Kč",
                "Eliška: úprava slevy na kurzy: 40 Kč",
                "Eliška: vrácení za lekci 2. 11. 2026, Housle 45 min: −410 Kč",
                "Eliška: nájemné, Housle 3/4, č. V-01: 900 Kč",
                "Eliška: vratná kauce, Housle 3/4, č. V-01: 2 000 Kč",
                "Celkem: 9 790 Kč",
                "Splatnost: 17. 12. 2026",
                "Číslo účtu: 1000000001/0100 (Songthrush)",
                "Variabilní symbol: 20260007",
                f"{LINK}/family/invoices/{uid(74)}",
            ],
        ),
        (
            "en",
            [
                "Eliška: 10 % off courses: −540 CZK",
                "Eliška: course discount adjusted: 40 CZK",
                "Eliška: money back for the lesson of 2. 11. 2026, Housle 45 min: −410 CZK",
                "Eliška: instrument rent, Housle 3/4, č. V-01: 900 CZK",
                "Eliška: returnable deposit, Housle 3/4, č. V-01: 2,000 CZK",
                "Total: 9,790 CZK",
                "Due date: 17. 12. 2026",
                "Variable symbol: 20260007",
            ],
        ),
    ],
)
def test_the_invoice_words_every_line(world, language, lines):
    world.event("billing.invoice_issued", invoice(world.family(language=language)))
    world.send()
    body = world.emails()[0].get_content()
    for expected in lines:
        assert expected in body


def test_events_sent_before_the_account_fields_leave_the_account_out(world):
    family = world.family()
    for event_type, make in (
        ("billing.invoice_issued", invoice),
        ("billing.reminder_due", reminder),
    ):
        data = make(family)
        del data["account_name"], data["account_number"]
        world.event(event_type, data)
    world.send()
    for message in world.emails():
        body = message.get_content()
        assert "Číslo účtu" not in body and "None" not in body
        assert "Variabilní symbol: 20260007" in body


def kinds(world):
    return sorted((m.channel, m.kind) for m in world.messages())


def everything(world, family):
    for event_type, data in events_for(family):
        if event_type == "school.lesson_cancelled":
            data = {**data, "same_day": True}
        world.event(event_type, data)
    world.event(
        "school.trial_invited",
        {
            "trial_id": uid(75),
            "family_id": family,
            "student_name": "E",
            "course_name": "x",
            "teacher_name": "y",
            "starts_at": "2026-12-08T15:00:00+01:00",
            "minutes": 45,
            "room": "r",
            "building": "b",
        },
    )
    world.event(
        "identity.signin_link_requested",
        {
            "email": "rodic1@home.test",
            "name": "R",
            "language": "cs",
            "url": f"{LINK}/signin/link#token=abc",
            "expires_at": "2026-12-03T10:30:00+01:00",
        },
    )


ALWAYS = [
    ("email", "invoice"),
    ("email", "lesson_moved"),
    ("email", "reminder"),
    ("email", "signin_link"),
    ("email", "trial_invitation"),
]


def test_switched_off_categories_are_not_queued_and_the_others_always_go(world):
    family = world.family()
    off = {
        "email": {
            "place_offer": False,
            "lesson_cancellation": False,
            "makeup_booking": False,
            "announcement": False,
            "trial_invitation": True,
            "lesson_moved": True,
        },
        "sms": {"lesson_cancellation": False},
    }
    assert world.parent(family, "PUT", "/family/preferences", json=off).status_code == 200
    everything(world, family)
    assert kinds(world) == ALWAYS


def test_each_switch_stands_for_itself(world):
    family = world.family()
    chosen = {
        "email": {
            "place_offer": True,
            "lesson_cancellation": False,
            "makeup_booking": True,
            "announcement": True,
            "trial_invitation": True,
            "lesson_moved": True,
        },
        "sms": {"lesson_cancellation": True},
    }
    world.parent(family, "PUT", "/family/preferences", json=chosen)
    everything(world, family)
    assert kinds(world) == sorted(
        [*ALWAYS, ("email", "place_offer"), ("email", "makeup_booking"),
         ("sms", "lesson_cancellation")]
    )


def test_a_choice_counts_when_the_message_is_queued(world):
    family = world.family()
    world.event("school.makeup_booked", booked(family))
    world.parent(
        family,
        "PUT",
        "/family/preferences",
        json={
            "email": {
                "place_offer": True,
                "lesson_cancellation": True,
                "makeup_booking": False,
                "announcement": True,
                "trial_invitation": True,
                "lesson_moved": True,
            },
            "sms": {"lesson_cancellation": True},
        },
    )
    world.send()
    assert len(world.files()) == 1


def test_typed_values_stay_on_one_line(world):
    evil = "x\n\nhttp://evil.test\r\n"
    family = world.family(parent_name=f"P{evil}", phone=f"1{evil}")
    pupils = refs((family, evil, evil))
    data = offered(family)
    data.update({k: evil for k in ("student_name", "course_name", "teacher_name", "time",
                                   "room", "building")})
    world.event("school.place_offered", data)
    world.event("school.lesson_cancelled", {**cancelled(pupils, True), "teacher_name": evil})
    world.event("school.lesson_moved", {**moved(pupils), "room": evil, "building": evil})
    world.event("school.makeup_booked", {**booked(family), "student_name": evil, "room": evil})
    world.event(
        "billing.invoice_issued",
        invoice(family, term_name=evil, account_name=evil, account_number=evil,
                number=evil, variable_symbol=evil, lines=[line("course", 1, evil, evil)]),
    )
    world.event("billing.reminder_due", reminder(family, number=evil, account_name=evil))
    world.send()
    assert len(world.files()) == 6
    for path in world.files() + world.files("sms"):
        assert "\nhttp://evil.test" not in path.read_text(encoding="utf-8")


def test_the_file_carries_the_time_of_the_event(world):
    family = world.family()
    message = world.event("school.makeup_booked", booked(family))
    clock.advance(timedelta(hours=1))
    world.send()
    assert world.files()[0].name.startswith("20261203T090000Z-")
    assert world.messages()[0].created_at == message.occurred_at
