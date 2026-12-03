"""Answering offers, the waiting list, the family area and the office's families."""

import uuid

from .conftest import MONDAY, created, refused


def status(town, application) -> str:
    return town.application(application["id"])["status"]


def versions(town) -> list[tuple]:
    return [(e["version"], e["status"]) for e in town.events("school.family_changed")]


def mine(town, application) -> dict:
    return town.as_parent(application["family"]["id"], "GET", "/family").json()


# --- accept, decline, withdraw -----------------------------------------------------------


def test_accepting_gives_a_place_from_the_start_date(town):
    application = town.applicant(1)
    created(town.offer(application, start_date="2026-10-05"))
    accepted = created(town.answer(application, "accept"), 200)
    assert accepted["status"] == "accepted" and accepted["offer"]["status"] == "accepted"
    place = accepted["enrolment"]
    assert (place["status"], place["start_date"], place["weekday"], place["start"]) == (
        "active",
        "2026-10-05",
        MONDAY,
        "15:00",
    )
    assert mine(town, application)["applications"][0]["enrolment"] == place
    refused(town.answer(application, "accept"), 409, "offer_closed")
    refused(town.answer(application, "decline"), 409, "offer_closed")
    offer_id = accepted["offer"]["id"]
    refused(town.post(f"/offers/{offer_id}/withdraw"), 409, "offer_closed")
    # The place stays taken, and the application is finished.
    refused(town.offer(town.applicant(2), start_date="2026-10-05"), 409, "teacher_busy")
    refused(town.offer(application, start="17:00"), 409, "application_state")
    refused(town.post(f"/applications/{application['id']}/queue"), 409, "application_state")
    refused(town.post(f"/applications/{application['id']}/close"), 409, "application_state")


def test_declining_frees_the_slot_and_closes_the_application(town):
    first, second = town.applicant(1), town.applicant(2)
    created(town.offer(first))
    declined = created(town.answer(first, "decline"), 200)
    assert (declined["status"], declined["offer"]["status"], declined["enrolment"]) == (
        "closed",
        "declined",
        None,
    )
    created(town.offer(second))
    refused(town.answer(first, "accept"), 409, "offer_closed")


def test_withdrawing_returns_the_application_to_where_it_was(town):
    new, waiting, third = town.applicant(1), town.applicant(2), town.applicant(3)
    created(town.post(f"/applications/{waiting['id']}/queue"), 200)
    for application, before, start in ((new, "new", "15:00"), (waiting, "waiting", "16:00")):
        offered = created(town.offer(application, start=start))
        path = f"/offers/{offered['offer']['id']}/withdraw"
        withdrawn = created(town.post(path), 200)
        assert (withdrawn["status"], withdrawn["offer"]["status"]) == (before, "withdrawn")
        refused(town.post(path), 409, "offer_closed")
        refused(town.answer(application, "accept"), 409, "offer_closed")
    created(town.offer(third))
    refused(town.post(f"/offers/{uuid.uuid4()}/withdraw"), 404, "offer_not_found")


# --- the waiting list --------------------------------------------------------------------


def test_the_waiting_list_is_ordered_by_application_time(town):
    group = town.group()
    members = [town.songbird(n) for n in (1, 2)]
    for member in members:
        created(town.group_offer(member, group))
        created(town.answer(member, "accept"), 200)
    first, second, violin = town.songbird(3), town.songbird(4), town.applicant(5)
    for application in (second, violin, first):  # queued in another order
        created(town.post(f"/applications/{application['id']}/queue"), 200)
    refused(town.group_offer(first, group), 409, "group_full")

    individual, songbirds = town.get("/waiting-lists").json()
    assert (individual["instrument"], individual["course"], individual["groups"]) == (
        "violin",
        None,
        [],
    )
    assert songbirds["course"]["id"] == town.songbirds
    assert [(e["id"], e["first"]) for e in songbirds["entries"]] == [
        (first["id"], True),
        (second["id"], False),
    ]
    assert [(g["id"], g["free"]) for g in songbirds["groups"]] == [(group["id"], 0)]

    # A place frees: the office sees who is first.
    created(town.post(f"/families/{members[0]['family']['id']}/left"), 200)
    songbirds = town.get("/waiting-lists").json()[1]
    assert songbirds["groups"][0]["free"] == 1
    assert songbirds["entries"][0]["id"] == first["id"] and songbirds["entries"][0]["first"]
    created(town.group_offer(first, group))
    assert [e["id"] for e in town.get("/waiting-lists").json()[1]["entries"]] == [second["id"]]


def test_which_applications_can_wait_or_be_closed(town):
    application = town.applicant(1)
    queue, close = (f"/applications/{application['id']}/{do}" for do in ("queue", "close"))
    assert created(town.post(queue), 200)["status"] == "waiting"
    refused(town.post(queue), 409, "application_state")
    assert created(town.post(close), 200)["status"] == "closed"
    refused(town.post(close), 409, "application_state")
    refused(town.offer(application), 409, "application_state")
    assert created(town.post(queue), 200)["status"] == "waiting"
    created(town.offer(application))
    refused(town.post(queue), 409, "application_state")
    refused(town.post(close), 409, "application_state")
    refused(town.post(f"/applications/{uuid.uuid4()}/queue"), 404, "application_not_found")


def test_closing_cancels_the_trial_ahead(town):
    first, second = town.applicant(1), town.applicant(2)
    created(town.trial(first))
    closed = created(town.post(f"/applications/{first['id']}/close"), 200)
    assert closed["trial"] is None
    created(town.trial(second))


# --- the family area ---------------------------------------------------------------------


def contacts(**changes) -> dict:
    return {
        "parent_name": "Eva Svobodová",
        "email": "Eva@New.test",
        "phone": "+420 999",
        "language": "en",
        "address": "Údolní 1, Brno",
        **changes,
    }


def test_a_parent_edits_contacts_and_children(town):
    application = town.applicant(1)
    family_id, student_id = application["family"]["id"], application["student"]["id"]
    saved = created(town.as_parent(family_id, "PUT", "/family", contacts()), 200)["family"]
    assert (saved["email"], saved["parent_name"], saved["language"], saved["address"]) == (
        "eva@new.test",
        "Eva Svobodová",
        "en",
        "Údolní 1, Brno",
    )
    assert saved["name"] == "Rodič 1"  # the office's
    event = town.events("school.family_changed")[-1]
    assert (event["version"], event["email"], event["phone"]) == (2, "eva@new.test", "+420 999")
    # Nothing different: no event.
    created(town.as_parent(family_id, "PUT", "/family", contacts()), 200)

    child = {"name": "Nové Jméno", "birth_date": "2018-02-03", "photo_consent": True}
    path = f"/family/students/{student_id}"
    saved = created(town.as_parent(family_id, "PUT", path, child), 200)
    assert saved == {**child, "id": student_id, "adult_self": False}
    assert mine(town, application)["students"] == [saved]
    assert [e["version"] for e in town.events("school.family_changed")] == [1, 2]


def test_the_email_of_another_family_is_refused(town):
    one, two = town.applicant(1), town.applicant(2)
    for response in (
        town.as_parent(one["family"]["id"], "PUT", "/family",
                       contacts(email="FAMILY2@home.test")),
        town.put(f"/families/{one['family']['id']}",
                 contacts(email="family2@home.test", name="X")),
        town.post("/families", contacts(email="family2@home.test")),
    ):
        refused(response, 409, "family_email_taken")
    assert mine(town, one)["family"]["email"] == "family1@home.test"
    assert len(town.events("school.family_changed")) == 2
    refused(
        town.as_parent(two["family"]["id"], "PUT", "/family", contacts(email="no")),
        422,
        "invalid_request",
    )


def test_a_parent_sees_and_changes_only_their_own(town):
    one, two = town.applicant(1), town.applicant(2)
    created(town.offer(one))
    offer_id = town.application(one["id"])["offer"]["id"]
    other = two["family"]["id"]
    seen = mine(town, two)
    assert [a["id"] for a in seen["applications"]] == [two["id"]]
    assert [s["id"] for s in seen["students"]] == [two["student"]["id"]]
    for answer in ("accept", "decline"):
        refused(
            town.as_parent(other, "POST", f"/family/offers/{offer_id}/{answer}"),
            404,
            "offer_not_found",
        )
    child = {"name": "X", "birth_date": "2018-02-03", "photo_consent": True}
    refused(
        town.as_parent(other, "PUT", f"/family/students/{one['student']['id']}", child),
        404,
        "student_not_found",
    )
    assert status(town, one) == "offered"
    assert mine(town, one)["students"][0]["name"] == "Dítě 1"
    refused(town.as_parent(uuid.uuid4(), "GET", "/family"), 404, "family_not_found")
    refused(town.call("parent", "GET", "/family"), 404, "family_not_found")


# --- the office's families ---------------------------------------------------------------


def test_the_office_adds_and_finds_families(town):
    added = created(town.post("/families", contacts()))
    family = added["family"]
    assert (family["name"], family["email"], added["students"]) == (
        "Eva Svobodová",
        "eva@new.test",
        [],
    )
    assert versions(town) == [(1, "active")]
    renamed = created(
        town.put(f"/families/{family['id']}", contacts(name="Svobodovi")), 200
    )["family"]
    assert renamed["name"] == "Svobodovi" and versions(town)[-1] == (2, "active")

    base = f"/families/{family['id']}"
    child = created(
        town.post(f"{base}/students", {"name": "Ondřej Svoboda", "birth_date": "2017-05-05"})
    )
    application = created(
        town.post(f"{base}/applications", {"student_id": child["id"], "instrument": "piano"})
    )
    assert (application["status"], application["instrument"]) == ("new", "piano")
    changed = town.put(
        f"/students/{child['id']}",
        {"name": "Ondřej Svoboda", "birth_date": "2017-05-05", "photo_consent": True},
    )
    assert changed.json()["photo_consent"] is True
    detail = town.get(base).json()
    assert [s["name"] for s in detail["students"]] == ["Ondřej Svoboda"]
    assert [a["id"] for a in detail["applications"]] == [application["id"]]
    assert versions(town) == [(1, "active"), (2, "active")]

    town.applicant(1)
    for q in ("svobod", "ondrej", "EVA@NEW", "999"):
        assert [f["id"] for f in town.get("/families", params={"q": q}).json()] == [family["id"]], q
    assert len(town.get("/families").json()) == 2
    assert town.get("/families", params={"q": "nobody"}).json() == []
    refused(
        town.post(f"{base}/applications", {"student_id": str(uuid.uuid4()), "instrument": "piano"}),
        404,
        "student_not_found",
    )
    refused(town.get(f"/families/{uuid.uuid4()}"), 404, "family_not_found")


def test_a_family_leaves_and_returns(town):
    offered = town.applicant(1)
    family_id = offered["family"]["id"]
    for instrument, name in (("piano", "Druhé"), ("violin", "Třetí")):
        town.apply(email="family1@home.test", student_name=name, instrument=instrument)
    _, enrolled, trialled = town.applications()
    created(town.offer(offered))
    created(town.offer(enrolled, course_id=town.course("piano"), teacher_id=town.jana,
                       room_id=town.piano_room))
    created(town.answer(enrolled, "accept"), 200)
    created(town.trial(trialled, start="17:00"))

    left = created(town.post(f"/families/{family_id}/left"), 200)
    assert left["family"]["status"] == "left" and left["family"]["left_at"]
    one, two, three = left["applications"]
    assert (one["status"], one["offer"]["status"]) == ("closed", "withdrawn")
    assert (two["status"], two["enrolment"]["status"]) == ("accepted", "ended")
    assert (three["status"], three["trial"]) == ("closed", None)
    assert versions(town)[-1] == (2, "left")
    created(town.post(f"/families/{family_id}/left"), 200)  # nothing changes
    assert len(versions(town)) == 2
    # Their times are free again.
    other = town.applicant(2)
    created(town.trial(other, start="17:00"))
    created(town.offer(other))
    created(town.offer(town.applicant(3), teacher_id=town.jana, room_id=town.piano_room))
    # Nothing is placed for a family that has left.
    base = f"/families/{family_id}"
    refused(town.post(f"/applications/{one['id']}/queue"), 409, "family_left")
    refused(
        town.post(f"{base}/applications",
                  {"student_id": offered["student"]["id"], "instrument": "piano"}),
        409,
        "family_left",
    )
    refused(
        town.post(f"{base}/students", {"name": "Čtvrté", "birth_date": "2018-01-01"}),
        409,
        "family_left",
    )
    assert len(town.get(base).json()["students"]) == 3
    # The public form still takes an application, and changes nothing about the family.
    town.apply(email="family1@home.test", student_name="Dítě 1", instrument="cello")
    late = town.applications()[-1]
    assert late["family"]["status"] == "left"
    refused(town.trial(late), 409, "family_left")
    refused(town.offer(late, course_id=town.course("cello")), 409, "family_left")

    returned = created(town.post(f"{base}/return"), 200)
    assert (returned["family"]["status"], returned["family"]["left_at"]) == ("active", None)
    assert [v for v in versions(town) if v[0] == 3] == [(3, "active")]
    created(town.post(f"/applications/{one['id']}/queue"), 200)
