"""Buildings, rooms and courses."""
from datetime import time

from sqlalchemy import select

from st_common.errors import ApiError

from .models import Building, Course, OpeningHours, Room

NAMES = {"piano": ("Klavír", "Piano"), "violin": ("Housle", "Violin"), "cello": ("Violoncello", "Cello"),
         "guitar": ("Kytara", "Guitar"), "flute": ("Flétna", "Flute"), "drums": ("Bicí", "Drums"),
         "singing": ("Zpěv", "Singing")}
INSTRUMENTS = tuple(NAMES)
LENGTHS = (30, 45, 60)


def building(s, name: str, **kw) -> Building:
    b = Building(name=name, **kw)
    s.add(b)
    s.flush()
    return b


def hours(s, building_id: str, weekday: int, opens: time | None, closes: time | None) -> None:
    """None = closed that day."""
    row = s.scalar(select(OpeningHours).where(OpeningHours.building_id == building_id,
                                              OpeningHours.weekday == weekday))
    if opens is None or closes is None:
        if row:
            s.delete(row)
    else:
        if closes <= opens:
            raise ApiError("bad_times")
        if row is None:
            row = OpeningHours(building_id=building_id, weekday=weekday)
            s.add(row)
        row.opens, row.closes = opens, closes
    s.flush()


def room(s, building_id: str, name: str, **kw) -> Room:
    r = Room(building_id=building_id, name=name, **kw)
    s.add(r)
    s.flush()
    return r


def course(s, **kw) -> Course:
    if kw["kind"] == "individual":
        if kw.get("instrument") not in INSTRUMENTS:
            raise ApiError("invalid", fields="instrument")
        kw.update(capacity=1, duration=None, price_code=None)
    elif not (kw.get("duration") and kw.get("price_code") and kw.get("capacity", 0) >= 1):
        raise ApiError("invalid", fields="duration, price_code, capacity")
    c = Course(**kw)
    s.add(c)
    s.flush()
    return c


def ensure_instruments(s) -> dict[str, Course]:
    """The school's individual lessons exist from the first start."""
    have = {c.instrument: c for c in s.scalars(select(Course).where(Course.kind == "individual"))}
    for key, (cs, en) in NAMES.items():
        if key not in have:
            have[key] = course(s, kind="individual", instrument=key, name_cs=cs, name_en=en)
    return have
