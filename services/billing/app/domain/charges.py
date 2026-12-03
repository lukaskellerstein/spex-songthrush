"""What each enrolment costs (research R8). Whole numbers only; rounding is always down."""

from collections.abc import Hashable, Sequence
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Charge:
    """One enrolment of one family in one term."""

    enrolment: Hashable
    student: Hashable
    born: date
    price: int  # the course's term price
    n: int  # lessons in the term
    k: int  # lessons charged
    due_nothing: bool = False  # lapsed, or ended before its first lesson
    invoiced: int = 0  # invoice lines less credit notes


@dataclass(frozen=True)
class Line:
    enrolment: Hashable
    amount: int  # what is due less what was already invoiced
    due: int
    discounted: bool
    first: bool  # nothing invoiced for it before


def _share(price: int, lessons: int, n: int, discounted: bool) -> int:
    if not n:
        return 0
    return price * lessons * (9 if discounted else 10) // (n * 10)


def discounted(charges: Sequence[Charge]) -> set[Hashable]:
    """Every child but the one with the highest total (ties: the eldest) gets 10 % off."""
    totals: dict[Hashable, int] = {}
    born: dict[Hashable, date] = {}
    for c in charges:
        if not c.due_nothing:
            totals[c.student] = totals.get(c.student, 0) + _share(c.price, c.k, c.n, False)
            born[c.student] = c.born
    if not totals:
        return set()
    full = min(totals, key=lambda s: (-totals[s], born[s], str(s)))
    return set(totals) - {full}


def lines(charges: Sequence[Charge]) -> list[Line]:
    """The one rule for first invoices, late joiners and recalculation: due less invoiced."""
    reduced = discounted(charges)
    found = []
    for c in charges:
        less = c.student in reduced
        due = 0 if c.due_nothing else _share(c.price, c.k, c.n, less)
        if due != c.invoiced:
            found.append(Line(c.enrolment, due - c.invoiced, due, less, c.invoiced == 0))
    return found


def money_back(price: int, *, n: int, lessons: int, discounted: bool) -> int:
    return _share(price, lessons, n, discounted)
