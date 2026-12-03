from datetime import UTC, date, datetime, time, timedelta

from common import clock


def test_prague_instant_in_winter_and_summer():
    winter = datetime(2026, 12, 4, 14, tzinfo=UTC)
    assert clock.prague_instant(date(2026, 12, 4), time(15)) == winter
    assert clock.prague_instant(date(2026, 9, 4), time(15)) == datetime(2026, 9, 4, 13, tzinfo=UTC)


def test_day_before_a_spring_change_is_23_wall_hours_but_24_real_hours():
    # Clocks go forward on 28 March 2027.
    lesson = clock.prague_instant(date(2027, 3, 28), time(15))
    assert lesson - clock.prague_instant(date(2027, 3, 27), time(14)) == timedelta(hours=24)
    assert lesson - clock.prague_instant(date(2027, 3, 27), time(15)) == timedelta(hours=23)


def test_day_before_an_autumn_change():
    # Clocks go back on 25 October 2026.
    lesson = clock.prague_instant(date(2026, 10, 25), time(15))
    assert lesson - clock.prague_instant(date(2026, 10, 24), time(15)) == timedelta(hours=25)


def test_prague_date_after_local_midnight():
    assert clock.prague_date(datetime(2026, 12, 3, 23, 30, tzinfo=UTC)) == date(2026, 12, 4)


def test_offset_only_when_enabled(tmp_path, monkeypatch):
    offset = tmp_path / "offset"
    offset.write_text("86400")
    monkeypatch.setenv("SONGTHRUSH_CLOCK_FILE", str(offset))
    monkeypatch.delenv("SONGTHRUSH_TEST_CLOCK", raising=False)
    assert abs(clock.now() - datetime.now(UTC)) < timedelta(seconds=5)
    monkeypatch.setenv("SONGTHRUSH_TEST_CLOCK", "1")
    assert clock.now() - datetime.now(UTC) > timedelta(hours=23)
