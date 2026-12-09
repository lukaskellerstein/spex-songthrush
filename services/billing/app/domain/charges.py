"""What each enrolment costs (research R8) and the family discount (004, R1, R5, R9).

Whole numbers only; rounding is always down, once per line, after all calculation."""

from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

RENT = 900  # CZK for each term, in full whenever the rental starts
DEPOSIT = 2000  # once for as long as the rental continues; never discounted


@dataclass(frozen=True)
class Rule:
    """The family discount of one term: the share taken off, and whether rent is covered."""

    percent: int
    covers_rent: bool = False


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
    percent: int = 0  # the share off when discounted, else 0


def _share(price: int, lessons: int, n: int, percent: int) -> int:
    if not n:
        return 0
    return price * lessons * (100 - percent) // (n * 100)


def discounted(
    charges: Sequence[Charge], renting: Mapping[Any, date] | None = None
) -> set[Hashable]:
    """Every child but the first gets the discount; the first has the highest course total
    (ties: the eldest). Rent does not count in the total. A child who only rents ranks with 0."""
    totals: dict[Hashable, int] = {}
    born: dict[Hashable, date] = {}
    for c in charges:
        if not c.due_nothing:
            totals[c.student] = totals.get(c.student, 0) + _share(c.price, c.k, c.n, 0)
            born[c.student] = c.born
    for student, birth in (renting or {}).items():
        if student not in totals:
            totals[student] = 0
            born[student] = birth
    if not totals:
        return set()
    full = min(totals, key=lambda s: (-totals[s], born[s], str(s)))
    return set(totals) - {full}


def lines(
    charges: Sequence[Charge],
    rule: Rule,
    renting: Mapping[Any, date] | None = None,
) -> list[Line]:
    """The one rule for first invoices, late joiners and recalculation: due less invoiced."""
    reduced = discounted(charges, renting) if rule.percent else set()
    found = []
    for c in charges:
        less = c.student in reduced
        percent = rule.percent if less else 0
        due = 0 if c.due_nothing else _share(c.price, c.k, c.n, percent)
        if due != c.invoiced:
            found.append(Line(c.enrolment, due - c.invoiced, due, less, c.invoiced == 0, percent))
    return found


def rent_due(rule: Rule, further: bool) -> int:
    """The rent of one rental for one term. The deposit has no such rule: it is never discounted."""
    if further and rule.covers_rent:
        return RENT * (100 - rule.percent) // 100
    return RENT


def rent_difference(due: int, invoiced: int) -> int:
    """What a new rent line holds: due less everything already on invoices for the term."""
    return due - invoiced


def money_back(price: int, *, n: int, lessons: int, percent: int) -> int:
    """The value of the given lessons at the price the family paid (`percent` 0 when not
    discounted)."""
    return _share(price, lessons, n, percent)
