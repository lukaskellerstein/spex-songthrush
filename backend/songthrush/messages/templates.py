"""Every kind of message, in Czech and English.

A template takes `{name}` (the parent) and the fields of the request's data. A field
called `date` or `..._date` is an ISO date and `weekday` is 0 (Monday) to 6; both are
written in the family's language.
"""

from dataclasses import dataclass
from datetime import date
from typing import Any


@dataclass(frozen=True)
class Kind:
    channel: str  # email, sms
    always: bool  # a parent cannot turn it off
    cs: tuple[str, str]  # subject, body; a text message has no subject
    en: tuple[str, str]


KINDS: dict[str, Kind] = {
    "signin_link": Kind(
        "email",
        True,
        (
            "Váš přihlašovací odkaz do Songthrush",
            "Dobrý den, {name},\n\npřihlaste se tímto odkazem:\n{link}\n\n"
            "Odkaz lze použít jednou a platí 15 minut.\n",
        ),
        (
            "Your Songthrush sign-in link",
            "Hello {name},\n\nsign in with this link:\n{link}\n\nIt works once, for 15 minutes.\n",
        ),
    ),
    "trial_invitation": Kind(
        "email",
        False,
        (
            "Pozvánka na zkušební hodinu",
            "Dobrý den, {name},\n\nzveme na bezplatnou zkušební hodinu: {student}, "
            "{date} v {time}, {place}, učitel: {teacher}.\n",
        ),
        (
            "Invitation to a trial lesson",
            "Hello {name},\n\nwe invite you to a free trial lesson: {student}, "
            "{date} at {time}, {place}, teacher: {teacher}.\n",
        ),
    ),
    "place_offer": Kind(
        "email",
        False,
        (
            "Nabídka místa",
            "Dobrý den, {name},\n\nmáme volné místo: {student}, {course}, {weekday} v {time}, "
            "{place}, učitel: {teacher}.\nPřijměte nebo odmítněte ho po přihlášení.\n",
        ),
        (
            "A place for you",
            "Hello {name},\n\nwe have a place: {student}, {course}, {weekday} at {time}, "
            "{place}, teacher: {teacher}.\nSign in to accept or decline it.\n",
        ),
    ),
    "lesson_cancelled": Kind(
        "email",
        False,
        (
            "Zrušená hodina",
            "Dobrý den, {name},\n\nhodina se ruší: {student}, {course}, {date} v {time}.\n",
        ),
        (
            "Lesson cancelled",
            "Hello {name},\n\nthis lesson is cancelled: {student}, {course}, {date} at {time}.\n",
        ),
    ),
    "lesson_cancelled_sms": Kind(
        "sms",
        False,
        ("", "Songthrush: hodina se ruší: {student}, {course}, {date} v {time}."),
        ("", "Songthrush: lesson cancelled: {student}, {course}, {date} at {time}."),
    ),
    "makeup_booked": Kind(
        "email",
        False,
        (
            "Náhradní hodina je rezervována",
            "Dobrý den, {name},\n\nnáhradní hodina: {student}, {date} v {time}, {place}, "
            "učitel: {teacher}.\n",
        ),
        (
            "Your make-up lesson is booked",
            "Hello {name},\n\nmake-up lesson: {student}, {date} at {time}, {place}, "
            "teacher: {teacher}.\n",
        ),
    ),
    "invoice": Kind(
        "email",
        True,
        (
            "Faktura {number}",
            "Dobrý den, {name},\n\nvystavili jsme fakturu {number} na {amount} Kč se splatností "
            "{due_date}. Najdete ji po přihlášení.\n",
        ),
        (
            "Invoice {number}",
            "Hello {name},\n\nwe have issued invoice {number} for CZK {amount}, due on "
            "{due_date}. Sign in to see it.\n",
        ),
    ),
    "reminder": Kind(
        "email",
        True,
        (
            "Upomínka: faktura {number}",
            "Dobrý den, {name},\n\nfaktura {number} na {amount} Kč byla splatná {due_date} "
            "a zatím není zaplacena.\n",
        ),
        (
            "Reminder: invoice {number}",
            "Hello {name},\n\ninvoice {number} for CZK {amount} was due on {due_date} "
            "and is not paid yet.\n",
        ),
    ),
    # The office writes the text itself.
    "office": Kind("email", False, ("{subject}", "{body}"), ("{subject}", "{body}")),
}

_WEEKDAYS = {
    "cs": ("pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota", "neděle"),
    "en": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
}
_MONTHS = (
    "January February March April May June July August September October November December"
).split()


def _written(key: str, value: Any, language: str) -> Any:
    if key == "weekday":
        return _WEEKDAYS[language][value]
    if key == "date" or key.endswith("_date"):
        day = date.fromisoformat(value)
        if language == "cs":
            return f"{day.day}. {day.month}. {day.year}"
        return f"{day.day} {_MONTHS[day.month - 1]} {day.year}"
    return value


def render(kind: str, language: str, values: dict[str, Any]) -> tuple[str, str]:
    """The subject and the body. A missing field raises KeyError."""
    subject, body = getattr(KINDS[kind], language)
    written = {key: _written(key, value, language) for key, value in values.items()}
    return subject.format_map(written), body.format_map(written)
