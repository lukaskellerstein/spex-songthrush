"""The contacts projection and the trial invitation email."""

import email
import uuid
from email import policy
from pathlib import Path

import pytest
from sqlalchemy import select, text

from app import delivery
from app.email import make_sender
from app.handlers import ContactMissing, subscriptions
from app.models import Contact
from app.sms import make_sms_sender
from songthrush_common import testing

from .conftest import send

FAMILY = str(uuid.uuid4())


@pytest.fixture
def handlers(settings):
    return subscriptions(settings.public_url, make_sender(settings), make_sms_sender(settings))


def family(version=1, **changes):
    return testing.envelope(
        "school.family_changed",
        {
            "family_id": FAMILY,
            "name": "Novákovi",
            "parent_name": "Eva Nováková",
            "email": "eva@home.test",
            "phone": "1",
            "language": "cs",
            "address": "",
            "status": "active",
            "version": version,
            **changes,
        },
    )


def invitation(**changes):
    return testing.envelope(
        "school.trial_invited",
        {
            "trial_id": str(uuid.uuid4()),
            "family_id": FAMILY,
            "student_name": "Eliška Nováková",
            "course_name": "Housle",
            "teacher_name": "Petr Dvořák",
            "starts_at": "2026-09-07T15:00:00+02:00",
            "minutes": 45,
            "room": "Malá",
            "building": "Hlavní budova",
            **changes,
        },
    )


def files(settings):
    return sorted((Path(settings.outbox_dir) / "email").glob("*.eml"))


def contact(db) -> Contact:
    with db.session() as session:
        return session.scalars(select(Contact)).one()


def test_the_projection_keeps_the_newest_version(db, handlers):
    testing.deliver(db, handlers, family(2))
    testing.deliver(db, handlers, family(3, email="new@home.test", language="en"))
    testing.deliver(db, handlers, family(3, email="repeated@home.test"))
    testing.deliver(db, handlers, family(1, email="older@home.test"))
    kept = contact(db)
    assert (kept.email, kept.name, kept.language, kept.version) == (
        "new@home.test",
        "Eva Nováková",
        "en",
        3,
    )


@pytest.mark.parametrize(
    "language,subject,lines",
    [
        ("cs", "Pozvánka na zkušební lekci",
         [
             "Termín: pondělí 7. 9. 2026 v 15:00 (45 minut)",
             "Místo: Hlavní budova, učebna Malá",
         ]),
        ("en", "Invitation to a trial lesson",
         ["When: Monday 7. 9. 2026 at 15:00 (45 minutes)", "Where: Hlavní budova, room Malá"]),
    ],
)
def test_one_email_in_the_family_language(db, settings, handlers, language, subject, lines):
    testing.deliver(db, handlers, family(language=language))
    message = invitation()
    assert testing.deliver(db, handlers, message) is True
    assert testing.deliver(db, handlers, message) is False
    # Even if the transaction was lost after the file had been written.
    with db.engine.begin() as connection:
        connection.execute(text("DELETE FROM inbox WHERE event_id = :id"), {"id": message.id})
    testing.deliver(db, handlers, message)
    send(db, settings)
    [path] = files(settings)
    assert str(delivery.message_id(message.id, "email", uuid.UUID(FAMILY))) in path.name
    parsed = email.message_from_bytes(path.read_bytes(), policy=policy.default.clone(utf8=True))
    assert parsed["To"].addresses[0].addr_spec == "eva@home.test"
    assert parsed["Subject"] == subject
    body = parsed.get_content()
    for line in [*lines, "Eliška Nováková", "Petr Dvořák", f"{settings.public_url}/family"]:
        assert line in body


def test_without_the_contact_it_is_retried(db, settings, handlers):
    message = invitation()
    with pytest.raises(ContactMissing):
        testing.deliver(db, handlers, message)
    send(db, settings)
    assert not (Path(settings.outbox_dir) / "email").exists()
    testing.deliver(db, handlers, family())
    assert testing.deliver(db, handlers, message) is True  # not remembered as handled
    send(db, settings)
    assert len(files(settings)) == 1


def test_typed_text_cannot_add_lines(db, settings, handlers):
    testing.deliver(db, handlers, family(parent_name="Eva\nhttp://evil.test"))
    testing.deliver(db, handlers, invitation(student_name="A\n\nhttp://evil.test"))
    send(db, settings)
    assert "\nhttp://evil.test" not in files(settings)[0].read_text()
