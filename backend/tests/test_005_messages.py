"""Spec 005 Messages."""

import socket
from email import message_from_bytes
from email.policy import default

import pytest
from test_004_timetable import TUESDAY, School, at

from songthrush.common import events
from songthrush.common.fields import MESSAGE_REQUESTED
from songthrush.messages.sms import OutboxTextSender, TextMessage

ALWAYS = {"invoice", "reminder", "signin_link"}
OPTIONAL = {
    "trial_invitation",
    "place_offer",
    "lesson_cancelled",
    "lesson_cancelled_sms",
    "makeup_booked",
    "office",
}
CANCELLED = {"student": "Anna", "course": "Housle", "date": "2030-12-03", "time": "15:00"}


@pytest.fixture
def school(world):
    made = School(world)
    world.deliver("identity", "messages", source="school")
    return made


def emails(world):
    files = sorted((world.outbox / "email").glob("*.eml"))
    return [message_from_bytes(file.read_bytes(), policy=default) for file in files]


def texts(world):
    return [file.read_text() for file in sorted((world.outbox / "sms").glob("*.txt"))]


def account_of(school, email):
    """The account id of a family, as the services that send messages know it."""
    from sqlalchemy import select

    from songthrush.school.models import Family

    with school.world.db("school") as db:
        return db.scalar(select(Family.account_id).where(Family.email == email))


def request(world, kind, account_id, **data):
    """What the spec of an event does to have its message sent."""
    with world.db("school") as db:
        events.publish(
            db, MESSAGE_REQUESTED, {"kind": kind, "account_id": account_id, "data": data}
        )
    world.deliver("messages", source="school")


def parent(school, email):
    client = school.sign_in_parent(email)
    school.world.deliver("messages")  # the link itself
    return at(school.world, "messages", client)


def test_a1_a_text_message_is_one_file_in_the_outbox(world, monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("a connection to a provider")

    monkeypatch.setattr(socket.socket, "connect", no_network)
    sender = OutboxTextSender(str(world.outbox))
    message = TextMessage("+420 000 000 001", "Hodina dnes odpadá.")
    sender.send(message, "message-1")
    sender.send(message, "message-1")
    assert texts(world) == ["To: +420 000 000 001\n\nHodina dnes odpadá.\n"]


def test_a1_a_text_message_kind_goes_to_the_familys_phone(school):
    world = school.world
    request(world, "lesson_cancelled_sms", account_of(school, "smith@example.com"), **CANCELLED)
    [text] = texts(world)
    assert text.startswith("To: +420 000 smith\n\n")
    assert "Anna" in text and "3 December 2030" in text
    assert emails(world) == []


def test_a2_messages_use_the_familys_language_and_are_logged(school):
    world = school.world
    for email in ("novak@example.com", "smith@example.com"):
        request(world, "lesson_cancelled", account_of(school, email), **CANCELLED)
    sent = {m["To"]: m for m in emails(world)}
    czech, english = sent["novak@example.com"], sent["smith@example.com"]
    assert czech["Subject"] == "Zrušená hodina"
    assert "3. 12. 2030" in czech.get_content()
    assert english["Subject"] == "Lesson cancelled"
    assert "3 December 2030" in english.get_content()

    # The sign-in link too, whichever language the sign-in page had.
    asked = {"email": "smith@example.com", "language": "cs"}
    assert world.client().post("/api/identity/parent-link", json=asked).status_code == 202
    world.deliver("messages")
    [link] = [m for m in emails(world) if "#token=" in m.get_content()]
    assert link["Subject"] == "Your Songthrush sign-in link"
    assert "/signin?lang=en#token=" in link.get_content()

    office = at(world, "messages", school.api)
    log = office.get("/api/messages/log").json()
    assert sorted((row["kind"], row["to"], row["language"]) for row in log) == [
        ("lesson_cancelled", "novak@example.com", "cs"),
        ("lesson_cancelled", "smith@example.com", "en"),
        ("signin_link", "smith@example.com", "en"),
    ]
    assert all("token" not in str(row) for row in log)


def test_a2_a_message_for_a_family_not_yet_heard_of_waits(school):
    world = school.world
    with pytest.raises(LookupError):
        request(world, "lesson_cancelled", "not-known-yet", **CANCELLED)
    assert emails(world) == []


def test_a3_a_parent_turns_each_kind_on_or_off_except_the_ones_that_always_go(school):
    world = school.world
    mine = parent(school, "novak@example.com")
    choices = {c["kind"]: c for c in mine.get("/api/messages/my/choices").json()}
    assert set(choices) == ALWAYS | OPTIONAL
    assert all(c["on"] for c in choices.values())
    assert {kind for kind, c in choices.items() if c["always"]} == ALWAYS

    for kind in ALWAYS:
        url = f"/api/messages/my/choices/{kind}"
        assert mine.put(url, json={"on": False}).status_code == 422
    for kind in OPTIONAL:
        url = f"/api/messages/my/choices/{kind}"
        assert mine.put(url, json={"on": False}).status_code == 200
    assert mine.put("/api/messages/my/choices/nothing", json={"on": False}).status_code == 404

    account = account_of(school, "novak@example.com")
    before = len(emails(world))
    request(world, "lesson_cancelled", account, **CANCELLED)
    request(world, "lesson_cancelled_sms", account, **CANCELLED)
    assert (len(emails(world)), texts(world)) == (before, [])
    invoice = {"number": "2030-0001", "amount": 4500, "due_date": "2030-09-16"}
    request(world, "invoice", account, **invoice)
    assert len(emails(world)) == before + 1

    # Back on, and another family's choices were never touched.
    assert mine.put("/api/messages/my/choices/lesson_cancelled", json={"on": True}).json()
    request(world, "lesson_cancelled", account, **CANCELLED)
    request(world, "lesson_cancelled", account_of(school, "smith@example.com"), **CANCELLED)
    assert len(emails(world)) == before + 3

    office = at(world, "messages", school.api)
    assert office.get("/api/messages/my/choices").status_code == 403
    assert mine.get("/api/messages/log").status_code == 403


def test_a4_the_office_writes_to_a_teachers_a_courses_or_all_parents_once(school):
    world = school.world
    # Both Novák children learn the violin with the first teacher, one Smith with the other.
    school.planned([school.anna])
    school.planned([school.ben], start="16:00")
    school.planned(
        [school.cyril],
        teacher_id=school.other,
        weekday=TUESDAY,
        instrument_id=school.piano,
        room_id=school.piano_room,
    )

    def write(**audience):
        before = {m["Message-ID"] or m.as_string() for m in emails(world)}
        body = {"subject": "Koncert", "body": "Přijďte {všichni}.", **audience}
        response = school.api.post("/api/school/office-emails", json=body)
        assert response.status_code == 202, response.text
        world.deliver("messages", source="school")
        new = [m for m in emails(world) if (m["Message-ID"] or m.as_string()) not in before]
        for message in new:
            assert message["Subject"] == "Koncert"
            assert message.get_content() == "Přijďte {všichni}.\n"
        # Each run starts from an empty outbox.
        for file in (world.outbox / "email").glob("*.eml"):
            file.unlink()
        return response.json()["families"], sorted(m["To"] for m in new)

    novak, smith, stary = "novak@example.com", "smith@example.com", "stary@example.com"
    assert write(audience="teacher", teacher_id=school.teacher) == (1, [novak])
    assert write(audience="teacher", teacher_id=school.other) == (1, [smith])
    assert write(audience="instrument", course_id=school.violin) == (1, [novak])
    assert write(audience="instrument", course_id=school.piano) == (1, [smith])
    assert write(audience="group", course_id=school.group) == (0, [])
    assert write(audience="school") == (3, [novak, smith, stary])

    # A family that turned office email off gets none; one that left is not written to.
    mine = parent(school, smith)
    assert mine.put("/api/messages/my/choices/office", json={"on": False}).status_code == 200
    [gone] = [f for f in school.api.get("/api/school/families").json() if f["email"] == stary]
    left = {**gone, "left_on": "2020-01-31"}
    assert school.api.put(f"/api/school/families/{gone['id']}", json=left).status_code == 200
    world.deliver("messages", source="school")
    for file in (world.outbox / "email").glob("*.eml"):
        file.unlink()
    assert write(audience="school") == (2, [novak])

    url = "/api/school/office-emails"
    body = {"audience": "school", "subject": "A", "body": "B"}
    for wrong in (
        {**body, "subject": "A\nBcc: x@example.com"},
        {**body, "body": " "},
        {**body, "audience": "teacher"},
        {**body, "audience": "group"},
    ):
        assert school.api.post(url, json=wrong).status_code == 422, wrong
    assert (
        school.api.post(url, json={**body, "audience": "group", "course_id": 999}).status_code
        == 404
    )
    assert at(world, "school", mine).post(url, json=body).status_code == 403
