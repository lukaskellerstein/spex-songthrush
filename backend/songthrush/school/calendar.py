"""Czech public holidays and the teaching days of a school year."""

from datetime import date, timedelta

from songthrush.school.models import SchoolYear

FIXED = {
    (1, 1): "Den obnovy samostatného českého státu, Nový rok",
    (5, 1): "Svátek práce",
    (5, 8): "Den vítězství",
    (7, 5): "Den slovanských věrozvěstů Cyrila a Metoděje",
    (7, 6): "Den upálení mistra Jana Husa",
    (9, 28): "Den české státnosti",
    (10, 28): "Den vzniku samostatného československého státu",
    (11, 17): "Den boje za svobodu a demokracii",
    (12, 24): "Štědrý den",
    (12, 25): "1. svátek vánoční",
    (12, 26): "2. svátek vánoční",
}


def easter_sunday(year: int) -> date:
    """The Gregorian computus."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    wd = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * wd) // 433
    month = (h + wd - 7 * m + 90) // 25
    day = (h + wd - 7 * m + 33 * month + 19) % 32
    return date(year, month, day)


def czech_holidays(year: int) -> dict[date, str]:
    """The public holidays of one calendar year."""
    easter = easter_sunday(year)
    holidays = {date(year, month, day): name for (month, day), name in FIXED.items()}
    holidays[easter - timedelta(days=2)] = "Velký pátek"
    holidays[easter + timedelta(days=1)] = "Velikonoční pondělí"
    return dict(sorted(holidays.items()))


def holidays_of(year: SchoolYear) -> dict[date, str]:
    """The public holidays from the first day of term 1 to the last day of term 2."""
    return {
        day: name
        for calendar_year in (year.year, year.year + 1)
        for day, name in czech_holidays(calendar_year).items()
        if year.term1_start <= day <= year.term2_end
    }


def teaching_days(year: SchoolYear) -> list[date]:
    """Every day of the two terms that is no public holiday and in no break.

    Weekends are not left out here: the opening hours of the buildings say on which
    weekdays there are lessons.
    """
    off = set(holidays_of(year))
    for pause in year.breaks:
        day, end = date.fromisoformat(pause["start"]), date.fromisoformat(pause["end"])
        while day <= end:
            off.add(day)
            day += timedelta(days=1)
    days = []
    for start, end in ((year.term1_start, year.term1_end), (year.term2_start, year.term2_end)):
        day = start
        while day <= end:
            if day not in off:
                days.append(day)
            day += timedelta(days=1)
    return days
