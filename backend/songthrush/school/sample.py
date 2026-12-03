"""Made-up setup, people and timetable. Adds what is missing; never changes what is there."""

from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush.school import sample_people, sample_timetable
from songthrush.school.models import Building, GroupCourse, Instrument, Room, SchoolYear


def _hours(weekdays: range, opens: str, closes: str) -> list[dict[str, Any]]:
    return [{"weekday": day, "opens": opens, "closes": closes} for day in weekdays]


# (room, piano, grand piano, drum room, size)
BUILDINGS = [
    (
        "Hlavní budova",
        _hours(range(0, 5), "13:00", "20:00") + _hours(range(5, 6), "09:00", "13:00"),
        [
            ("Sál", True, True, False, 20),
            ("Učebna 1", True, False, False, 12),
            ("Učebna 2", True, False, False, 4),
            ("Učebna 3", True, False, False, 4),
            ("Učebna 4", False, False, False, 12),
            ("Učebna 5", False, False, False, 4),
            ("Učebna 6", False, False, False, 4),
            ("Bicí", False, False, True, 3),
        ],
    ),
    (
        "Zahradní domek",
        _hours(range(0, 4), "14:00", "19:00"),
        [
            ("Zahrada 1", True, False, False, 10),
            ("Zahrada 2", False, False, False, 4),
            ("Zahrada 3", False, False, False, 4),
        ],
    ),
]

INSTRUMENTS = ["Klavír", "Housle", "Violoncello", "Kytara", "Flétna", "Bicí", "Zpěv"]
NEEDS = {"Klavír": "piano", "Bicí": "drums"}  # the others fit any room

# (name, kind, level, min age, max age, size limit, minutes)
GROUPS = [
    ("Hudební teorie 1", "theory", 1, 6, 99, 10, 45),
    ("Hudební teorie 2", "theory", 2, 7, 99, 10, 45),
    ("Hudební teorie 3", "theory", 3, 8, 99, 10, 45),
    ("Hudební teorie 4", "theory", 4, 9, 99, 10, 45),
    ("Little Songbirds", "songbirds", None, 4, 6, 10, 45),
    ("Smyčcový soubor", "ensemble", None, 8, 99, 12, 60),
    ("Komorní soubor", "ensemble", None, 12, 99, 15, 60),
]

BREAKS = [
    ("Podzimní prázdniny", "2026-10-29", "2026-10-30"),
    ("Vánoční prázdniny", "2026-12-23", "2027-01-03"),
    ("Pololetní prázdniny", "2027-01-29", "2027-01-29"),
    ("Jarní prázdniny", "2027-03-08", "2027-03-12"),
    ("Velikonoční prázdniny", "2027-03-25", "2027-03-25"),
]


def load(db: Session) -> None:
    for name, hours, rooms in BUILDINGS:
        building = db.scalar(select(Building).where(Building.name == name))
        if building is None:
            building = Building(name=name, hours=hours)
            db.add(building)
            db.flush()
        present = set(db.scalars(select(Room.name).where(Room.building_id == building.id)))
        for room, piano, grand, drums, size in rooms:
            if room not in present:
                db.add(
                    Room(
                        building_id=building.id,
                        name=room,
                        piano=piano,
                        grand_piano=grand,
                        drum_room=drums,
                        size=size,
                    )
                )

    instruments = set(db.scalars(select(Instrument.name)))
    db.add_all(
        Instrument(name=name, needs=NEEDS.get(name, "none"))
        for name in INSTRUMENTS
        if name not in instruments
    )

    groups = set(db.scalars(select(GroupCourse.name)))
    for name, kind, level, min_age, max_age, size_limit, minutes in GROUPS:
        if name not in groups:
            db.add(
                GroupCourse(
                    name=name,
                    kind=kind,
                    level=level,
                    min_age=min_age,
                    max_age=max_age,
                    size_limit=size_limit,
                    length_minutes=minutes,
                )
            )

    if db.get(SchoolYear, 2026) is None:
        db.add(
            SchoolYear(
                year=2026,
                term1_start=date(2026, 9, 1),
                term1_end=date(2027, 1, 31),
                term2_start=date(2027, 2, 1),
                term2_end=date(2027, 6, 30),
                breaks=[{"name": n, "start": s, "end": e} for n, s, e in BREAKS],
            )
        )

    db.flush()
    sample_people.load(db)
    sample_timetable.load(db)
