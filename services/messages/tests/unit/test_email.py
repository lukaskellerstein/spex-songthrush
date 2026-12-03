from email import message_from_bytes
from email.policy import default

import pytest

from app.adapters.email import FileEmailSender
from app.domain.templates import TEMPLATES
from common import clock

pytestmark = pytest.mark.unit


def test_writes_one_file_with_czech_text(tmp_path):
    FileEmailSender(str(tmp_path)).send("k1", "rodic@example.test", "Přihlášení", "Dobrý den")
    (file,) = (tmp_path / "email").iterdir()
    assert file.name == f"{clock.today().isoformat()}_k1.eml"
    message = message_from_bytes(file.read_bytes(), policy=default)
    assert message["Subject"] == "Přihlášení"
    assert "Dobrý den" in message.get_content()


def test_same_key_is_not_written_again_even_on_a_later_day(tmp_path, monkeypatch):
    sender = FileEmailSender(str(tmp_path))
    sender.send("invoice-2026-0001", "a@example.test", "s", "first")
    later = clock.today().replace(year=clock.today().year + 1)
    monkeypatch.setattr(clock, "today", lambda: later)
    sender.send("invoice-2026-0001", "a@example.test", "s", "second")
    (file,) = (tmp_path / "email").iterdir()
    assert "first" in file.read_text()


def test_every_template_exists_in_both_languages():
    for languages in TEMPLATES.values():
        assert set(languages) == {"cs", "en"}
