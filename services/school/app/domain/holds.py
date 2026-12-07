"""What a family with a long unpaid invoice cannot get (002 FR-009)."""

from datetime import date


def no_new_place(blocked: bool, term_first_day: date, today: date) -> bool:
    """A term has started from its first day."""
    return blocked and term_first_day > today
