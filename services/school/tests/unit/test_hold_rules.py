"""No new place in a coming term for a blocked family (002 FR-009)."""

from datetime import date, timedelta

import pytest

from app.domain.holds import no_new_place

TODAY = date(2027, 1, 11)


@pytest.mark.parametrize(
    ("blocked", "days_ahead", "refused"),
    [
        (False, 1, False),
        (True, 1, True),
        (True, 0, False),  # the term has started
        (True, -1, False),
    ],
)
def test_only_a_term_not_yet_started_is_closed_to_a_blocked_family(blocked, days_ahead, refused):
    assert no_new_place(blocked, TODAY + timedelta(days=days_ahead), TODAY) is refused
