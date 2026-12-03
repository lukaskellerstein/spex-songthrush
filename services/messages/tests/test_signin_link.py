import email
from datetime import UTC, datetime, timedelta
from email import policy
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import delivery, rules
from app.config import Settings
from app.email import make_sender
from app.handlers import subscriptions
from app.main import build_app
from app.sms import make_sms_sender
from songthrush_common import clock, testing

from .conftest import send


def handlers(settings):
    return subscriptions(settings.public_url, make_sender(settings), make_sms_sender(settings))

URL = "http://localhost:8080/signin/link#token=" + "Ab1-_" * 30
EXPIRES = datetime(2026, 12, 3, 11, 30, tzinfo=UTC)


@pytest.fixture
def before_expiry():
    with clock.freeze(EXPIRES - timedelta(minutes=30)):
        yield


def event(language: str = "cs", name: str = "Jana Nováková", event_id=None):
    return testing.envelope(
        "identity.signin_link_requested",
        {
            "email": "jana@home.test",
            "name": name,
            "language": language,
            "url": URL,
            "expires_at": EXPIRES.isoformat(),
        },
        event_id,
    )


def files(settings):
    return sorted((Path(settings.outbox_dir) / "email").iterdir())


def handle(db, settings, message) -> bool:
    """Take the event and run the delivery."""
    new = testing.deliver(db, handlers(settings), message)
    send(db, settings)
    return new


@pytest.mark.parametrize(
    "language,subject,phrase",
    [
        ("cs", "Přihlášení do Songthrush", "Odkaz lze použít jen jednou a platí do 12:30"),
        ("en", "Sign in to Songthrush", "The link works once and is valid until 12:30"),
    ],
)
def test_file_in_the_family_language_with_the_link(db, settings, before_expiry, language,
                                                   subject, phrase):
    message = event(language)
    handle(db, settings, message)
    [path] = files(settings)
    row = delivery.message_id(message.id, "email", None)
    assert path.name == f"{message.occurred_at:%Y%m%dT%H%M%SZ}-{row}.eml"
    raw = path.read_bytes().decode("utf-8")
    assert f"\nSubject: {subject}\n" in raw  # readable, not encoded
    assert f"\n{URL}\n" in raw  # unbroken, on its own line
    assert phrase in raw
    assert "Content-Transfer-Encoding: 8bit" in raw

    parsed = email.message_from_bytes(path.read_bytes(), policy=policy.default.clone(utf8=True))
    assert parsed["To"].addresses[0].addr_spec == "jana@home.test"
    assert URL in parsed.get_content()


def test_czech_name_stays_readable_and_odd_names_are_safe(db, settings, before_expiry):
    handle(db, settings, event(name="Jana Nováková"))
    handle(db, settings, event(name='Eva "E," <x@y.test>\r\nBcc: spy@evil.test'))
    texts = [path.read_bytes().decode() for path in files(settings)]
    assert any("Jana Nováková" in t.split("\n\n")[0] for t in texts)
    for raw in texts:
        parsed = email.message_from_string(raw, policy=policy.default)
        assert [a.addr_spec for a in parsed["To"].addresses] == ["jana@home.test"]
        assert parsed["Bcc"] is None


def test_redelivery_leaves_one_file(db, settings, before_expiry):
    message = event()
    assert handle(db, settings, message) is True
    assert handle(db, settings, message) is False
    assert len(files(settings)) == 1
    # Even if the record of having handled it is lost.
    with db.engine.begin() as connection:
        connection.execute(text("DELETE FROM inbox"))
    assert handle(db, settings, message) is True
    assert len(files(settings)) == 1


def test_failure_to_write_is_tried_again(db, settings, tmp_path, before_expiry):
    (tmp_path / "blocked").write_text("a file where the directory should be")
    broken = Settings(**{**settings.model_dump(), "outbox_dir": str(tmp_path / "blocked")})
    testing.deliver(db, handlers(settings), event())
    send(db, broken)
    clock.advance(timedelta(seconds=1))
    send(db, settings)
    assert len(files(settings)) == 1


def test_unknown_language_falls_back_to_czech():
    assert rules.signin_link_email("de", "X", URL, EXPIRES)[0] == "Přihlášení do Songthrush"


def test_unknown_sender_is_refused(settings):
    with pytest.raises(ValueError):
        make_sender(Settings(**{**settings.model_dump(), "email_sender": "smtp"}))
    with pytest.raises(ValueError):
        make_sms_sender(Settings(**{**settings.model_dump(), "sms_sender": "gateway"}))


def test_service_starts_healthy_without_nats(settings, db):
    with TestClient(build_app(settings)) as client:
        assert client.get("/health").status_code == 200
