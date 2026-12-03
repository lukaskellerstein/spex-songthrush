"""The school year: terms, public holidays, breaks and the dates lessons fall on."""
from datetime import date, timedelta

from sqlalchemy import select

from st_common import clock
from st_common.errors import ApiError, not_found
from st_common.events import emit

from .models import DayOff, SchoolYear, Term


def easter_sunday(year: int) -> date:
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    ll = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * ll) // 433
    month = (h + ll - 7 * m + 90) // 25
    return date(year, month, (h + ll - 7 * m + 33 * month + 19) % 32)


def czech_holidays(year: int) -> list[tuple[date, str]]:
    easter = easter_sunday(year)
    fixed = [(1, 1, "Nový rok"), (5, 1, "Svátek práce"), (5, 8, "Den vítězství"), (7, 5, "Cyril a Metoděj"),
             (7, 6, "Jan Hus"), (9, 28, "Den české státnosti"), (10, 28, "Vznik Československa"),
             (11, 17, "Den boje za svobodu"), (12, 24, "Štědrý den"), (12, 25, "1. svátek vánoční"),
             (12, 26, "2. svátek vánoční")]
    days = [(date(year, m, d), n) for m, d, n in fixed]
    days += [(easter - timedelta(2), "Velký pátek"), (easter + timedelta(1), "Velikonoční pondělí")]
    return sorted(days)


def create_year(s, name: str, first: tuple[date, date], second: tuple[date, date], id: str | None = None,
                term_ids: tuple[str, str] | None = None) -> SchoolYear:
    if not (first[0] < first[1] < second[0] < second[1]):
        raise ApiError("bad_dates")
    year = SchoolYear(name=name, **({"id": id} if id else {}))
    s.add(year)
    s.flush()
    for number, (starts, ends) in enumerate((first, second), 1):
        extra = {"id": term_ids[number - 1]} if term_ids else {}
        s.add(Term(year_id=year.id, number=number, starts=starts, ends=ends, **extra))
    for y in range(first[0].year, second[1].year + 1):
        for day, holiday in czech_holidays(y):
            if first[0] <= day <= second[1]:
                s.add(DayOff(year_id=year.id, starts=day, ends=day, name=holiday, holiday=True))
    s.flush()
    emit(s, "year.saved", {"id": year.id, "name": year.name, "terms": [
        {"id": t.id, "number": t.number, "starts": t.starts, "ends": t.ends} for t in terms(s, year.id)]})
    return year


def terms(s, year_id: str) -> list[Term]:
    return list(s.scalars(select(Term).where(Term.year_id == year_id).order_by(Term.number)))


def get_term(s, term_id: str) -> Term:
    term = s.get(Term, term_id)
    if term is None:
        raise not_found()
    return term


def current_term(s) -> Term | None:
    """The term running today, else the next one."""
    return s.scalar(select(Term).where(Term.ends >= clock.today()).order_by(Term.starts).limit(1))


def is_day_off(s, term: Term, day: date) -> bool:
    return s.scalar(select(DayOff.id).where(DayOff.year_id == term.year_id, DayOff.starts <= day,
                                            DayOff.ends >= day).limit(1)) is not None


def teaching_dates(s, term: Term, weekday: int) -> list[date]:
    off = list(s.scalars(select(DayOff).where(DayOff.year_id == term.year_id)))
    day = term.starts + timedelta((weekday - term.starts.weekday()) % 7)
    out = []
    while day <= term.ends:
        if not any(o.starts <= day <= o.ends for o in off):
            out.append(day)
        day += timedelta(7)
    return out


def add_day_off(s, year_id: str, starts: date, ends: date, name: str) -> DayOff:
    from . import lessons

    if ends < starts or (ends - starts).days > 92:
        raise ApiError("bad_dates")
    if s.get(SchoolYear, year_id) is None:
        raise not_found()
    off = DayOff(year_id=year_id, starts=starts, ends=ends, name=name)
    s.add(off)
    s.flush()
    lessons.apply_days_off(s, year_id, starts, ends)
    return off


def remove_day_off(s, day_off_id: str) -> None:
    from . import lessons

    off = s.get(DayOff, day_off_id)
    if off is None or off.holiday:
        raise not_found()
    year_id, starts, ends = off.year_id, off.starts, off.ends
    s.delete(off)
    s.flush()
    lessons.restore_removed(s, year_id, starts, ends)
