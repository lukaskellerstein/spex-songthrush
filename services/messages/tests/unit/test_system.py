from datetime import datetime, timedelta

import pytest

from app.api.system import read_status

pytestmark = pytest.mark.unit

NOW = datetime.fromisoformat("2026-10-02T09:00:00+02:00")


def status(tmp_path, ok: str, last_ok: str):
    path = tmp_path / "status.json"
    path.write_text(f'{{"ok": {ok}, "at": "x", "last_ok": "{last_ok}", "error": ""}}')
    return read_status(path, NOW)


def test_a_good_night_and_a_failed_or_missed_one(tmp_path):
    recent = (NOW - timedelta(hours=7)).strftime("%Y-%m-%dT%H:%M:%S%z")
    old = (NOW - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%S%z")
    assert status(tmp_path, "true", recent)["overdue"] is False
    assert status(tmp_path, "false", recent)["ok"] is False
    assert status(tmp_path, "true", old)["overdue"] is True
    assert read_status(tmp_path / "none", NOW)["overdue"] is True
