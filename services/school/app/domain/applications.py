"""States of an application and the order of the waiting lists (FR-012, FR-013)."""

from collections.abc import Callable, Iterable

TRANSITIONS = {
    "unconfirmed": {"new", "waiting", "withdrawn"},
    "new": {"trial_booked", "waiting", "offered", "withdrawn"},
    "trial_booked": {"new", "waiting", "offered", "withdrawn"},
    "waiting": {"trial_booked", "offered", "withdrawn"},
    # Back to waiting when the office withdraws the offer.
    "offered": {"accepted", "declined", "waiting", "withdrawn"},
    "accepted": set[str](),
    "declined": set[str](),
    "withdrawn": set[str](),
}
CLOSED = ("accepted", "declined", "withdrawn")
STATES = tuple(TRANSITIONS)


def allowed(before: str, after: str) -> bool:
    return after in TRANSITIONS[before]


def in_order[T](entries: Iterable[T], key: Callable[[T], object]) -> list[T]:
    return sorted(entries, key=key)  # type: ignore[arg-type,type-var]


def waiting_key(kind: str, instrument: str | None, course_id: object) -> str:
    return instrument if kind == "individual" and instrument else str(course_id)
