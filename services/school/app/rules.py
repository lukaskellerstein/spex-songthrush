"""School rules as pure functions (AD-13): calendar, hours, availability, rooms, families.

Dates and times are Prague wall-clock `date` / `time` (AD-6). Weekdays are 0 (Monday) to
6 (Sunday). Date ranges include both ends; time ranges are half open, so 13:00-15:00 and
15:00-17:00 do not overlap.
"""

import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from datetime import date, datetime, time, timedelta
from typing import Hashable, Protocol

INSTRUMENTS = ("piano", "violin", "cello", "guitar", "flute", "drums", "singing")
LESSON_MINUTES = (30, 45, 60)
MAX_YEAR_DAYS = 400
# Lessons may be taught Monday to Saturday; other weekdays only if a building opens then.
USUAL_WEEKDAYS = frozenset(range(6))

# Czech public holidays on which there are no lessons: (month, day).
_FIXED_HOLIDAYS = (
    (1, 1),
    (5, 1),
    (5, 8),
    (7, 5),
    (7, 6),
    (9, 28),
    (10, 28),
    (11, 17),
    (12, 24),
    (12, 25),
    (12, 26),
)

DateRange = tuple[date, date]


# --- calendar ----------------------------------------------------------------------------


def easter_sunday(year: int) -> date:
    """Gregorian computus."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    el = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * el) // 433
    month = (h + el - 7 * m + 90) // 25
    day = (h + el - 7 * m + 33 * month + 19) % 32
    return date(year, month, day)


def public_holidays(year: int) -> frozenset[date]:
    """The fixed dates, Good Friday and Easter Monday."""
    easter = easter_sunday(year)
    fixed = {date(year, month, day) for month, day in _FIXED_HOLIDAYS}
    return frozenset(fixed | {easter - timedelta(days=2), easter + timedelta(days=1)})


def _days(start: date, end: date) -> Iterable[date]:
    # By ordinal, so a range ending on date.max does not overflow.
    return map(date.fromordinal, range(start.toordinal(), end.toordinal() + 1))


def holidays_between(start: date, end: date) -> list[date]:
    return sorted(
        day
        for year in range(start.year, end.year + 1)
        for day in public_holidays(year)
        if start <= day <= end
    )


def teaching_weekdays(opening_weekdays: Iterable[int]) -> frozenset[int]:
    """Monday to Saturday, and every other weekday on which some building opens."""
    return USUAL_WEEKDAYS | frozenset(opening_weekdays)


def teaching_dates(
    start: date, end: date, breaks: Sequence[DateRange], weekdays: Collection[int]
) -> list[date]:
    """The dates from `start` to `end` on `weekdays` that are neither holiday nor break."""
    holidays = set(holidays_between(start, end))
    return [
        day
        for day in _days(start, end)
        if day.weekday() in weekdays
        and day not in holidays
        and not any(first <= day <= last for first, last in breaks)
    ]


def lesson_dates(start: date, end: date, weekday: int, breaks: Sequence[DateRange]) -> list[date]:
    """The dates of a weekly lesson on `weekday` between `start` and `end`."""
    return teaching_dates(start, end, breaks, {weekday})


def terms_valid(terms: Sequence[DateRange]) -> bool:
    """Two terms, in order, not overlapping, at most MAX_YEAR_DAYS days, both ends counted."""
    if len(terms) != 2 or any(start > end for start, end in terms):
        return False
    (first_start, first_end), (second_start, second_end) = terms
    return first_end < second_start and (second_end - first_start).days + 1 <= MAX_YEAR_DAYS


def break_valid(school_break: DateRange, year: DateRange) -> bool:
    """Not reversed and inside the year (first day of term 1 to last day of term 2)."""
    start, end = school_break
    return year[0] <= start <= end <= year[1]


def ranges_overlap(one: DateRange, other: DateRange) -> bool:
    return one[0] <= other[1] and other[0] <= one[1]


# --- opening hours and availability ------------------------------------------------------


def hours_valid(hours: Sequence[tuple[int, time, time]]) -> bool:
    """(weekday, opens, closes): each opens before it closes, each weekday at most once."""
    weekdays = [weekday for weekday, _, _ in hours]
    return len(weekdays) == len(set(weekdays)) and all(a < b for _, a, b in hours)


def within_hours(
    hours: Mapping[int, tuple[time, time]], weekday: int, start: time, end: time
) -> bool:
    """Whether `start`-`end` lies inside a building's opening hours (weekday -> hours)."""
    if weekday not in hours:
        return False
    opens, closes = hours[weekday]
    return opens <= start and end <= closes


class Slot(Protocol):
    building_id: Hashable
    weekday: int
    start: time
    end: time


def availability_problem(
    slots: Sequence[Slot], hours: Mapping[Hashable, Mapping[int, tuple[time, time]]]
) -> str | None:
    """The error code of the first thing wrong with a teacher's availability, else None.

    `hours` is building id -> weekday -> (opens, closes).
    """
    if any(slot.start >= slot.end for slot in slots):
        return "hours_invalid"
    if not all(
        within_hours(hours.get(slot.building_id, {}), slot.weekday, slot.start, slot.end)
        for slot in slots
    ):
        return "availability_outside_hours"
    latest_end: dict[tuple, time] = {}
    for slot in sorted(slots, key=lambda s: (str(s.building_id), s.weekday, s.start)):
        key = (slot.building_id, slot.weekday)
        if key in latest_end and slot.start < latest_end[key]:
            return "availability_overlap"
        latest_end[key] = slot.end
    return None


# --- courses and rooms -------------------------------------------------------------------


def age_range_valid(min_age: int | None, max_age: int | None) -> bool:
    return min_age is None or max_age is None or min_age <= max_age


class CourseNeeds(Protocol):
    kind: str  # "individual" | "group"
    instrument: str | None
    size_limit: int | None


class RoomEquipment(Protocol):
    capacity: int
    piano: bool
    grand_piano: bool
    drum_kit: bool


def room_suits(course: CourseNeeds, room: RoomEquipment) -> bool:
    """Piano needs a piano or grand piano, drums a drum kit, a group room for its size limit.

    A group whose size limit is not set yet suits no room.
    """
    if course.kind == "group":
        return course.size_limit is not None and room.capacity >= course.size_limit
    if course.instrument == "piano":
        return room.piano or room.grand_piano
    if course.instrument == "drums":
        return room.drum_kit
    return True


# --- families and applications -----------------------------------------------------------

LANGUAGES = ("cs", "en")
ADULT_AGE = 18
MAX_AGE = 120
APPLY_WINDOW = timedelta(minutes=15)
APPLIES_PER_ADDRESS = 20
# Course names for applications and trials that name an instrument only.
INSTRUMENT_NAMES = {
    "piano": {"cs": "Klavír", "en": "Piano"},
    "violin": {"cs": "Housle", "en": "Violin"},
    "cello": {"cs": "Violoncello", "en": "Cello"},
    "guitar": {"cs": "Kytara", "en": "Guitar"},
    "flute": {"cs": "Flétna", "en": "Flute"},
    "drums": {"cs": "Bicí", "en": "Drums"},
    "singing": {"cs": "Zpěv", "en": "Singing"},
}

# The same as identity's, which makes the parent account from this address.
_EMAIL = re.compile(r"^[^@\s,;<>\"()]+@[^@\s,;<>\"()]+\.[^@\s,;<>\"()]+$")


def normalise_email(email: str) -> str:
    return email.strip().lower()


def is_email(email: str) -> bool:
    return len(email) <= 254 and email.isprintable() and _EMAIL.match(email) is not None


def age_on(birth_date: date, day: date) -> int:
    """Completed years; born on 29 February, a year completes on 1 March."""
    before_birthday = (day.month, day.day) < (birth_date.month, birth_date.day)
    return day.year - birth_date.year - before_birthday


def birth_date_valid(birth_date: date, today: date) -> bool:
    return birth_date <= today and age_on(birth_date, today) <= MAX_AGE


def age_allowed(age: int, min_age: int | None, max_age: int | None) -> bool:
    """Both ends included; an end that is not set does not limit."""
    return (min_age is None or age >= min_age) and (max_age is None or age <= max_age)


def one_target(instrument: str | None, course_id: object | None) -> bool:
    """An application names an instrument or a group course, exactly one of them."""
    return (instrument is None) != (course_id is None)


def same_child(name: str, birth_date: date, other_name: str, other_birth_date: date) -> bool:
    def plain(value: str) -> str:
        return " ".join(value.split()).casefold()

    return birth_date == other_birth_date and plain(name) == plain(other_name)


# --- personal data -----------------------------------------------------------------------

ERASED_STUDENT = "(smazáno)"
ERASED_BIRTH_DATE = date(1900, 1, 1)


def erasure_date(left_on: date) -> date:
    """One calendar year after a family left (A20); of 29 February that is 1 March."""
    try:
        return left_on.replace(year=left_on.year + 1)
    except ValueError:
        return date(left_on.year + 1, 3, 1)


def stream_message_goes(
    event_type: str, data: Mapping, erased: Collection[str], now: datetime
) -> bool:
    """Whether a message leaves the stream: one that names an erased family, or a sign-in
    link past its time (it holds an address and a link). The word that a family was
    erased stays: a service may not have heard it yet."""
    if event_type == "school.family_erased":
        return False
    if event_type == "identity.signin_link_requested":
        if datetime.fromisoformat(data["expires_at"]) <= now:
            return True
    if data.get("family_id") in erased:
        return True
    return any(ref.get("family_id") in erased for ref in data.get("families") or ())
