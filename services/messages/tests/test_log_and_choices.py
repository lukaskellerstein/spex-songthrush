"""The office's sent log, and the parents' switches."""

from datetime import timedelta

import pytest

from songthrush_common import clock, testing

from .conftest import ok, refused, uid
from .test_delivery import TOKEN, link
from .test_events import booked, cancelled, refs

ALL_ON = {
    "email": {
        "place_offer": True,
        "lesson_cancellation": True,
        "makeup_booking": True,
        "announcement": True,
        "trial_invitation": True,
        "lesson_moved": True,
    },
    "sms": {"lesson_cancellation": True},
}


def log(world, **params):
    return ok(world.office("GET", "/log", params=params))


def test_newest_first_with_when_to_whom_and_what(world):
    family = world.family()
    world.event("school.makeup_booked", booked(family))
    first = clock.now()
    clock.advance(timedelta(minutes=1))
    world.event("school.lesson_cancelled", cancelled(refs((family, "E", "x")), same_day=True))
    page = log(world)
    assert page["more"] is False
    assert [i["status"] for i in page["items"]] == ["queued"] * 3
    assert [i["sent_at"] for i in page["items"]] == [None] * 3
    clock.advance(timedelta(minutes=1))
    world.send()
    items = log(world)["items"]
    assert items[-1]["kind"] == "makeup_booking"
    oldest = items[-1]
    assert (oldest["channel"], oldest["name"], oldest["address"], oldest["status"]) == (
        "email",
        "Rodič 1",
        "rodic1@home.test",
        "sent",
    )
    assert oldest["subject"] == "Náhradní lekce je rezervovaná"
    assert "Petr Dvořák" in oldest["body"]
    assert oldest["queued_at"].startswith(first.isoformat()[:16])
    assert oldest["sent_at"] > oldest["queued_at"]
    sms = [i for i in items if i["channel"] == "sms"]
    assert [(i["address"], i["subject"]) for i in sms] == [("+420 600 000 001", "")]


def test_a_link_is_never_in_an_answer(world):
    link(world)
    for _ in range(2):  # while queued, and after it went
        [item] = log(world)["items"]
        assert item["body"] is None
        assert TOKEN not in world.office("GET", "/log").text
        assert log(world, q=TOKEN[:6])["items"] == []  # nor can it be searched for
        assert len(log(world, q="link@home")["items"]) == 1
        world.send()


def test_search(world):
    for number in (1, 2):
        world.event("school.makeup_booked", booked(world.family(number)))
    world.family(1, name="Novákovi", version=9)
    found = lambda q: sorted(i["address"] for i in log(world, q=q)["items"])  # noqa: E731
    both = ["rodic1@home.test", "rodic2@home.test"]
    assert found("RODIČ 2") == ["rodic2@home.test"]
    assert found("rodic1@") == ["rodic1@home.test"]
    assert found("náhradní") == both  # the subject
    assert found("dvořák") == both  # the text
    assert found("novákovi") == ["rodic1@home.test"]  # the family
    assert found("  ") == both
    for wildcard in ("%", "_", "\\"):
        assert found(wildcard) == []


def test_older_pages(world):
    family = world.family()
    for number in range(53):
        world.event("school.makeup_booked", {**booked(family), "student_name": f"žák {number}"})
        clock.advance(timedelta(seconds=1))
    first, second = log(world), log(world, offset=50)
    assert (len(first["items"]), first["more"]) == (50, True)
    assert (len(second["items"]), second["more"]) == (3, False)
    assert "žák 52" in first["items"][0]["body"]
    assert "žák 0\n" in second["items"][-1]["body"]
    assert not {i["id"] for i in first["items"]} & {i["id"] for i in second["items"]}
    refused(world.office("GET", "/log", params={"offset": -1}), 422, "invalid_request")


def test_everything_is_on_until_switched_off(world):
    family, other = uid(1), uid(2)
    assert ok(world.parent(family, "GET", "/family/preferences")) == ALL_ON
    chosen = {
        "email": {**ALL_ON["email"], "announcement": False},
        "sms": {"lesson_cancellation": False},
    }
    assert ok(world.parent(family, "PUT", "/family/preferences", json=chosen)) == chosen
    assert ok(world.parent(family, "PUT", "/family/preferences", json=chosen)) == chosen
    assert ok(world.parent(family, "GET", "/family/preferences")) == chosen
    assert ok(world.parent(other, "GET", "/family/preferences")) == ALL_ON
    ok(world.parent(family, "PUT", "/family/preferences", json=ALL_ON))
    assert ok(world.parent(family, "GET", "/family/preferences")) == ALL_ON


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"email": ALL_ON["email"]},
        {**ALL_ON, "invoice": False},
        {**ALL_ON, "email": {**ALL_ON["email"], "invoice": False}},
        {**ALL_ON, "sms": {}},
        {**ALL_ON, "sms": {"lesson_cancellation": True, "announcement": False}},
        {**ALL_ON, "sms": {"lesson_cancellation": "no"}},
    ],
)
def test_extra_or_missing_switches_are_refused(world, body):
    response = world.parent(uid(1), "PUT", "/family/preferences", json=body)
    refused(response, 422, "invalid_request")


def test_an_account_without_a_family(world):
    for method, body in (("GET", None), ("PUT", ALL_ON)):
        response = world.http.request(
            method, "/family/preferences", headers=testing.headers("parent"), json=body
        )
        refused(response, 404, "family_not_found")
