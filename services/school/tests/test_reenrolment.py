"""Re-enrolment: places held for the next term until a date."""

import uuid

from .conftest import MONDAY, TUESDAY, at, created, refused
from .test_lessons import job

DEADLINE = "2027-01-15"


def open_round(town, deadline=DEADLINE, term=None):
    return town.put(f"/reenrolments/{(term or town.term2)['id']}", {"deadline": deadline})


def rows(town) -> list[dict]:
    return created(town.get(f"/reenrolments/{town.term2['id']}"), 200)["rows"]


def answer(town, who, action, family=None):
    path = f"/family/reenrolments/{who['enrolment']}/{action}"
    return town.as_parent(family or who["family"], "POST", path)


def next_term(town, **params) -> list[dict]:
    return town.lessons(**{"from": "2027-02-01", **params})


def offer_next_term(town, number=9, **changes):
    return town.offer(town.applicant(number), start_date="2027-02-01", **changes)


def test_opening_holds_every_place(town):
    who = town.enrol()
    refused(open_round(town, term=town.term1), 422, "no_previous_term")
    refused(open_round(town, "2027-02-01"), 422, "deadline_invalid")
    refused(open_round(town, "2026-08-19"), 422, "deadline_invalid")
    opened = created(open_round(town), 200)
    assert opened["deadline"] == DEADLINE
    assert [(r["enrolment_id"], r["status"], r["problem"]) for r in opened["rows"]] == [
        (who["enrolment"], "pending", None)
    ]
    mine = created(town.as_parent(who["family"], "GET", "/family/reenrolments"), 200)
    assert [(r["status"], r["deadline"], r["start"], r["weekday"]) for r in mine] == [
        ("pending", DEADLINE, "15:00", MONDAY)
    ]
    refused(offer_next_term(town), 409, "teacher_busy")
    refused(offer_next_term(town, 8, teacher_id=town.jana), 409, "room_busy")
    # Opening again moves the date.
    assert created(open_round(town, "2027-01-20"), 200)["rows"][0]["deadline"] == "2027-01-20"
    assert len(rows(town)) == 1


def test_confirming_by_the_date_keeps_time_teacher_and_room(town):
    town.prices()
    who, stranger = town.enrol(1), town.enrol(2, start="16:00")
    created(open_round(town), 200)
    refused(answer(town, who, "confirm", stranger["family"]), 404, "reenrolment_not_found")
    refused(answer(town, who, "decline", stranger["family"]), 404, "reenrolment_not_found")
    at(DEADLINE, "23:00")  # inclusive
    assert created(answer(town, who, "confirm"), 200)["status"] == "confirmed"
    made = next_term(town, teacher_id=town.petr)
    assert len(made) == 21 and made[0]["date"] == "2027-02-01"
    assert {(r["start"], r["room_id"], r["teacher_id"]) for r in made} == {
        ("15:00", town.plain_room, town.petr)
    }
    event = town.events("school.enrolment_changed")[-1]
    assert (event["term_id"], event["lessons_total"], event["lessons_billable"],
            event["status"], event["term_price"]) == (town.term2["id"], 21, 21, "active", 7810)
    assert event["enrolment_id"] != who["enrolment"]
    refused(answer(town, who, "confirm"), 409, "reenrolment_closed")
    refused(answer(town, who, "decline"), 409, "reenrolment_closed")


def test_declined_and_passed_places_are_free(town):
    one, two = town.enrol(1), town.enrol(2, start="16:00")
    created(open_round(town), 200)
    created(answer(town, one, "decline"), 200)
    created(offer_next_term(town, 8))
    refused(offer_next_term(town, 9, start="16:00"), 409, "teacher_busy")
    at("2027-01-16")
    assert [r["status"] for r in rows(town)] == ["declined", "expired"]
    created(offer_next_term(town, 7, start="16:00"))  # even before the job has run
    job(town, "expire-reenrolments")
    refused(answer(town, two, "confirm"), 409, "reenrolment_closed")
    refused(town.post(f"/reenrolments/{two['enrolment']}/confirm"), 409, "reenrolment_closed")
    assert next_term(town) == []


def test_a_group_slot_is_copied_and_its_places_counted(town):
    group = town.group()
    one, two = town.member(1, group), town.member(2, group)
    created(open_round(town), 200)
    groups = created(town.get("/groups"), 200)
    copy = next(g for g in groups if g["term"]["id"] == town.term2["id"])
    assert (copy["teacher_id"], copy["room_id"], copy["weekday"], copy["start"], copy["taken"]) == (
        town.jana, town.hall, TUESDAY, "16:00", 2,
    )
    refused(town.group_offer(town.songbird(3), copy, "2027-02-02"), 409, "group_full")
    refused(town.delete(f"/groups/{copy['id']}"), 409, "group_in_use")
    created(answer(town, one, "confirm"), 200)
    created(town.post(f"/reenrolments/{two['enrolment']}/decline"), 200)
    made = next_term(town)
    assert made and all(len(r["students"]) == 1 for r in made)
    created(town.group_offer(town.songbird(4), copy, "2027-02-02"))


def test_a_place_accepted_during_the_round_is_asked_too(town):
    created(open_round(town), 200)
    who = town.enrol()
    assert [r["enrolment_id"] for r in rows(town)] == [who["enrolment"]]
    created(town.post(f"/reenrolments/{who['enrolment']}/confirm"), 200)  # the office may
    assert len(next_term(town)) == 21


def test_a_slot_taken_before_the_round_is_reported_and_refused(town):
    who = town.enrol()
    created(offer_next_term(town))
    opened = created(open_round(town), 200)
    assert [r["problem"] for r in opened["rows"]] == ["teacher_busy"]
    refused(answer(town, who, "confirm"), 409, "teacher_busy")
    assert next_term(town) == [] and rows(town)[0]["status"] == "pending"


def test_a_family_that_leaves_declines(town):
    who = town.enrol()
    created(open_round(town), 200)
    created(town.post(f"/families/{who['family']}/left"), 200)
    assert [r["status"] for r in rows(town)] == ["declined"]
    created(offer_next_term(town))
    refused(town.put(f"/reenrolments/{uuid.uuid4()}", {"deadline": DEADLINE}), 404,
            "term_not_found")
