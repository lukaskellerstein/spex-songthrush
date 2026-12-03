from datetime import datetime

import pytest

from app.domain import applications as states

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "path",
    [
        ["unconfirmed", "new", "trial_booked", "offered", "accepted"],
        ["unconfirmed", "new", "offered", "declined"],
        ["unconfirmed", "waiting", "offered", "waiting", "offered", "accepted"],
        ["unconfirmed", "new", "trial_booked", "waiting", "withdrawn"],
    ],
)
def test_allowed_paths(path):
    for before, after in zip(path, path[1:], strict=False):
        assert states.allowed(before, after), (before, after)


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("unconfirmed", "offered"),
        ("new", "accepted"),
        ("accepted", "withdrawn"),
        ("declined", "offered"),
        ("withdrawn", "new"),
    ],
)
def test_other_moves_are_refused(before, after):
    assert not states.allowed(before, after)


def test_waiting_list_is_ordered_by_time_of_submission():
    rows = [("b", datetime(2026, 9, 2)), ("a", datetime(2026, 9, 1))]
    assert [name for name, _ in states.in_order(rows, key=lambda r: r[1])] == ["a", "b"]


def test_one_list_per_instrument_or_per_group_course():
    assert states.waiting_key("individual", "violin", "c1") == "violin"
    assert states.waiting_key("group", None, "c2") == "c2"
