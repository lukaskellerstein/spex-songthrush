"""Audit findings 1, 6 and 10: the families are told of a changed or ended placement, a
cancellation taken back and an open re-enrolment, whatever they switched off."""

import pytest

from .conftest import uid
from .test_events import LINK, refs

PLACEMENT = {
    "from": "2027-02-01",
    "teacher_name": "Jana Malá",
    "weekday": 2,
    "time": "16:00",
    "room": "Klavírní",
    "building": "Hlavní budova",
}


def delivered(world):
    world.send()
    assert world.texts() == []  # none of these is a text message
    return [(str(m["Subject"]), m.get_content()) for m in world.emails()]


def families(world, language):
    family = world.family(1, language=language)
    # Every switch off: these messages still go.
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
    return refs((family, "Eliška", "Housle 45 min"))


@pytest.mark.parametrize(
    "language,change,subject,phrases",
    [
        ("cs", "moved", "Změna rozvrhu", ["od 1. 2. 2027", "středa v 16:00", "Jana Malá"]),
        ("en", "moved", "Timetable change", ["from 1. 2. 2027", "Wednesday at 16:00"]),
        ("cs", "ended", "Konec lekcí", ["od 1. 2. 2027 už tyto lekce nebudou"]),
        ("en", "ended", "Your lessons end", ["from 1. 2. 2027"]),
    ],
)
def test_finding_1_a_changed_or_ended_placement_is_told(world, language, change, subject, phrases):
    pupils = families(world, language)
    world.event("school.placement_changed", {**PLACEMENT, "change": change, "families": pupils})
    [(sent, body)] = delivered(world)
    assert sent == subject
    for phrase in [*phrases, "Eliška: Housle 45 min", f"{LINK}/family"]:
        assert phrase in body, phrase


@pytest.mark.parametrize(
    "language,sentence",
    [
        ("cs", "Eliška (Housle 45 min): poslední lekce jsou před 12. 11. 2026."),
        ("en", "Eliška (Housle 45 min): the last lessons are before 12. 11. 2026."),
    ],
)
def test_finding_1_a_change_that_moves_an_end_says_the_new_end(world, language, sentence):
    [mine] = families(world, language)
    other = world.family(2, language=language)
    pupils = [{**mine, "end_date": "2026-11-12"}, *refs((other, "Matěj", "Housle 45 min"))]
    world.event("school.placement_changed", {**PLACEMENT, "change": "moved", "families": pupils})
    bodies = [body for _, body in delivered(world)]
    assert len(bodies) == 2
    assert [sentence in body for body in bodies].count(True) == 1
    assert [("12. 11. 2026" in body) for body in bodies].count(True) == 1


@pytest.mark.parametrize(
    "language,subject,phrase",
    [
        ("cs", "Zrušení lekce 3. 12. 2026 neplatí", "počítá jako proběhlá"),
        ("en", "The lesson of 3. 12. 2026 was not cancelled", "counts as held"),
    ],
)
def test_finding_6_a_restored_lesson_is_told(world, language, subject, phrase):
    pupils = families(world, language)
    world.event(
        "school.lesson_restored",
        {
            "lesson_id": uid(75),
            "families": pupils,
            "starts_at": "2026-12-03T09:00:00+01:00",
            "teacher_name": "Petr Dvořák",
        },
    )
    [(sent, body)] = delivered(world)
    assert sent == subject and phrase in body


@pytest.mark.parametrize(
    "language,subject,phrase",
    [
        ("cs", "Potvrďte místo na další pololetí", "Potvrďte do 15. 1. 2027"),
        ("en", "Confirm your place for next term", "Confirm by 15. 1. 2027"),
    ],
)
def test_finding_10_an_open_round_is_told_once_per_family(world, language, subject, phrase):
    [one] = families(world, language)
    pupils = [one, {**one, "student_name": "Jakub"}]
    world.event("school.reenrolment_opened", {"families": pupils, "deadline": "2027-01-15"})
    [(sent, body)] = delivered(world)
    assert sent == subject
    assert phrase in body and "Eliška" in body and "Jakub" in body
