"""The public application form (A16)."""

from datetime import timedelta

from app.jobs import forget_apply_attempts
from app.models import ApplyAttempt
from songthrush_common import clock, testing
from sqlalchemy import func, select

from .conftest import created, refused

RECEIVED = {"status": "received"}


def test_a_new_family_applies(town):
    assert created(town.apply(email="Eva@Home.test", language="en")) == RECEIVED
    [application] = town.applications()
    assert application["status"] == "new"
    assert (application["instrument"], application["course"]) == ("violin", None)
    assert application["days"] == [0, 1] and application["times"] == "po 15. hodině"
    family, student = application["family"], application["student"]
    assert (family["email"], family["name"], family["language"], family["status"]) == (
        "eva@home.test",
        "Eva Nováková",
        "en",
        "active",
    )
    assert (student["name"], student["adult_self"], student["photo_consent"]) == (
        "Eliška Nováková",
        False,
        False,
    )
    assert town.events("school.family_changed") == [
        {
            "family_id": family["id"],
            "name": "Eva Nováková",
            "parent_name": "Eva Nováková",
            "email": "eva@home.test",
            "phone": "+420 111 222 333",
            "language": "en",
            "address": "",
            "status": "active",
            "version": 1,
        }
    ]


def test_the_options_of_the_form(town):
    options = town.get("/apply/options", role=None).json()
    assert len(options["instruments"]) == 7 and len(options["courses"]) == 7
    songbirds = next(c for c in options["courses"] if c["id"] == town.songbirds)
    assert (songbirds["min_age"], songbirds["max_age"], songbirds["minutes"]) == (4, 6, 45)


def test_an_adult_applies_for_themselves(town):
    created(town.apply(for_self=True, student_name=None, birth_date="1960-01-01"))
    [application] = town.applications()
    assert application["student"]["name"] == "Eva Nováková"
    assert application["student"]["adult_self"] is True
    refused(town.apply(for_self=True, student_name=None, birth_date="2010-01-01"), 422,
            "invalid_request")


def test_invalid_applications_store_nothing(town):
    wrong = [
        {"email": "nobody"},
        {"parent_name": "  "},
        {"phone": None},
        {"student_name": None},
        {"birth_date": None},
        {"birth_date": "2027-01-01"},
        {"language": "de"},
        {"instrument": "harp"},
        {"instrument": None},  # neither
        {"course_id": town.songbirds},  # both
        {"minutes": 40},
        {"days": [7]},
        {"times": "x" * 1001},
    ]
    for changes in wrong:
        refused(town.apply(**changes), 422, "invalid_request")
    for course_id in (town.course(), "6f3b8f0e-5f0a-4c7e-9a53-1d2b7c9e4a10"):
        refused(town.apply(instrument=None, course_id=course_id), 404, "course_not_found")
    assert town.applications() == [] and town.get("/families").json() == []
    assert town.events("school.family_changed") == []


def test_a_known_email_gets_the_application_and_changes_nothing(town):
    first = town.apply()
    again = town.apply(
        email="EVA@home.test",
        parent_name="Somebody Else",
        phone="999",
        language="en",
        address="Elsewhere 1",
        student_name="eliška  nováková",  # the same child
        photo_consent=True,
        instrument="piano",
    )
    assert (again.status_code, again.json()) == (first.status_code, first.json()) == (201, RECEIVED)
    [family] = town.get("/families").json()
    assert (family["parent_name"], family["phone"], family["language"], family["address"]) == (
        "Eva Nováková",
        "+420 111 222 333",
        "cs",
        "",
    )
    assert family["students"] == ["Eliška Nováková"]
    one, two = town.applications()
    assert one["student"] == two["student"] and two["student"]["photo_consent"] is False
    assert len(town.events("school.family_changed")) == 1

    # Another birth date is another child.
    created(town.apply(birth_date="2018-01-01"))
    assert len(town.get("/families").json()[0]["students"]) == 2
    assert len(town.events("school.family_changed")) == 1


def test_a_flood_from_one_address_is_refused(town):
    for number in range(20):
        created(town.apply(address="10.9.9.9", email=f"f{number}@home.test"))
    # Refused applications are not counted.
    refused(town.apply(address="10.9.9.9", email="nobody"), 422, "invalid_request")
    response = town.apply(address="10.9.9.9", email="last@home.test")
    refused(response, 429, "too_many_attempts")
    assert response.json()["params"] == {"minutes": 15}
    assert len(town.applications()) == 20
    created(town.apply(address="10.9.9.8", email="last@home.test"))

    clock.set_now(clock.now() + timedelta(minutes=15, seconds=1))
    created(town.apply(address="10.9.9.9", email="later@home.test"))
    with town.db.session() as session:
        forget_apply_attempts(session)
    with town.db.session() as session:
        assert session.scalar(select(func.count()).select_from(ApplyAttempt)) == 1


def test_applying_needs_the_csrf_header_only(town):
    response = town.http.post("/apply", json={}, headers={})
    refused(response, 403, "csrf_header_missing")
    refused(town.http.post("/apply", json={}, headers=testing.CSRF_HEADERS), 422, "invalid_request")
