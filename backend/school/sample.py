"""Made-up sample data: part of ./scripts/sample-data.sh, never run by itself."""

import os
from datetime import date, time

from sqlalchemy.orm import Session

from common.db import make_engine, make_sessions
from common.sample_data import (
    FIRST_NAMES,
    SURNAMES,
    TEACHERS,
    sample_id,
    teacher_email,
)
from school import families, setup_api
from school.models import (
    Availability,
    Building,
    Family,
    OpeningHours,
    Room,
    Teacher,
    TeacherCourse,
)


def minutes(hour: int, minute: int = 0) -> int:
    value = time(hour, minute)
    return value.hour * 60 + value.minute


# building key -> (name, weekdays with hours)
BUILDINGS = {
    "main": ("Hlavní budova", [(d, 13, 20) for d in range(5)] + [(5, 9, 13)]),
    "garden": ("Zahradní domek", [(d, 14, 19) for d in range(4)]),
}
# (key, building, name, capacity, piano, grand, drum)
ROOMS = [
    ("hall", "main", "Sál", 20, True, True, False),
    ("m1", "main", "Učebna 1", 5, True, False, False),
    ("m2", "main", "Učebna 2", 5, True, False, False),
    ("m3", "main", "Učebna 3", 8, True, False, False),
    ("drum", "main", "Bicí učebna", 4, False, False, True),
    ("m5", "main", "Učebna 5", 10, False, False, False),
    ("m6", "main", "Učebna 6", 6, False, False, False),
    ("m7", "main", "Učebna 7", 6, False, False, False),
    ("g1", "garden", "Zahradní 1", 8, True, False, False),
    ("g2", "garden", "Zahradní 2", 8, False, False, False),
    ("g3", "garden", "Zahradní 3", 5, False, False, False),
]
INSTRUMENTS = [
    ("piano", "Klavír", "Piano"), ("violin", "Housle", "Violin"),
    ("cello", "Violoncello", "Cello"), ("guitar", "Kytara", "Guitar"),
    ("flute", "Flétna", "Flute"), ("drums", "Bicí", "Drums"), ("singing", "Zpěv", "Singing"),
]
# (key, czech, english, price group, minutes, size, min age, max age)
GROUPS = [
    *[(f"theory{i}", f"Hudební nauka {i}", f"Music theory {i}", "theory", 45, 10, 6 + i, 99)
      for i in range(1, 5)],
    ("songbirds", "Zpěváčci", "Little Songbirds", "songbirds", 45, 10, 4, 6),
    ("strings", "Smyčcový soubor", "String ensemble", "ensemble", 60, 15, 8, 99),
    ("band", "Komorní soubor", "Chamber ensemble", "ensemble", 60, 15, 10, 99),
]
PRICES = [("individual", 30, 5400), ("individual", 45, 7800), ("individual", 60, 10200),
          ("theory", 45, 2900), ("songbirds", 45, 3200), ("ensemble", 60, 2400)]
YEAR = setup_api.YearIn(
    name="2026/27",
    term1_start=date(2026, 9, 1), term1_end=date(2027, 1, 31),
    term2_start=date(2027, 2, 1), term2_end=date(2027, 6, 30),
)
BREAKS = [
    ("Podzimní prázdniny", date(2026, 10, 29), date(2026, 10, 30)),
    ("Vánoční prázdniny", date(2026, 12, 23), date(2027, 1, 3)),
    ("Pololetní prázdniny", date(2027, 1, 29), date(2027, 1, 29)),
    ("Jarní prázdniny", date(2027, 3, 8), date(2027, 3, 12)),
    ("Velikonoční prázdniny", date(2027, 3, 25), date(2027, 3, 25)),
]
# What each of the 22 teachers teaches.
SPECIALTIES = (["piano"] * 5 + ["violin"] * 3 + ["cello"] * 2 + ["guitar"] * 3 + ["flute"] * 2
               + ["drums"] * 2 + ["singing"] * 2 + ["theory"] * 2 + ["songbirds"])


def load_school(session: Session) -> None:
    for key, (title, opening) in BUILDINGS.items():
        session.add(Building(id=sample_id(key), name=title))
        session.flush()
        for weekday, start, end in opening:
            session.add(OpeningHours(building_id=sample_id(key), weekday=weekday,
                                     start=minutes(start), end=minutes(end)))
    for key, building, name, capacity, piano, grand, drum in ROOMS:
        session.add(Room(id=sample_id(key), building_id=sample_id(building), name=name,
                         capacity=capacity, has_piano=piano, has_grand=grand, is_drum=drum))
    session.flush()
    for key, czech, english in INSTRUMENTS:
        body = setup_api.CourseIn(kind="individual", name_cs=czech, name_en=english,
                                  instrument=key)
        setup_api.create_course(session, body, sample_id(key))
    for key, czech, english, group, length, size, youngest, oldest in GROUPS:
        body = setup_api.CourseIn(kind="group", name_cs=czech, name_en=english,
                                  price_group=group, minutes=length, size_limit=size,
                                  min_age=youngest, max_age=oldest)
        setup_api.create_course(session, body, sample_id(key))
    year = setup_api.create_year(session, YEAR, sample_id("2026/27"))
    for title, first, last in BREAKS:
        session.add(setup_api.Closure(year_id=year.id, name=title, kind="break",
                                      start=first, end=last))
    for group, length, amount in PRICES:
        setup_api.set_price(session, year.id,
                            setup_api.PriceIn(price_group=group, minutes=length, amount=amount))


def load_teachers(session: Session) -> None:
    theory = [f"theory{i}" for i in range(1, 5)]
    for index, ((key, name), specialty) in enumerate(zip(TEACHERS, SPECIALTIES, strict=True)):
        teacher = session.get(Teacher, sample_id(key)) or Teacher(id=sample_id(key))
        teacher.name, teacher.email, teacher.active = name, teacher_email(key), True
        session.add(teacher)
        session.flush()
        courses = theory if specialty == "theory" else [specialty]
        if index in (5, 8):  # a violinist and a cellist lead the ensembles
            courses = courses + ["strings", "band"]
        # Every fourth teacher works in both buildings, a few only two afternoons.
        buildings = ["main", "garden"] if index % 4 == 0 and specialty != "drums" else (
            ["garden"] if index % 7 == 3 and specialty != "drums" else ["main"])
        for building in buildings:
            for course in courses:
                session.add(TeacherCourse(teacher_id=teacher.id, course_id=sample_id(course),
                                          building_id=sample_id(building)))
        part_time = index % 6 == 5
        for weekday, start, end in BUILDINGS["main"][1] if "main" in buildings else []:
            garden_day = "garden" in buildings and weekday in (1, 3)
            if garden_day or (part_time and weekday not in (0, 2)):
                continue
            session.add(Availability(teacher_id=teacher.id, building_id=sample_id("main"),
                                     weekday=weekday, start=minutes(start), end=minutes(end)))
        for weekday, start, end in BUILDINGS["garden"][1] if "garden" in buildings else []:
            if "main" in buildings and weekday not in (1, 3):
                continue
            session.add(Availability(teacher_id=teacher.id, building_id=sample_id("garden"),
                                     weekday=weekday, start=minutes(start), end=minutes(end)))


def load_families(session: Session) -> None:
    for index, surname in enumerate(SURNAMES):
        english = index >= 33
        children = 1 + (index % 3 == 0) + (index % 11 == 0)
        adult = index % 13 == 12  # an adult student is a family of one
        students = []
        for child in range(1 if adult else children):
            age = 45 if adult else 5 + (index + child * 4) % 12
            students.append(families.StudentIn(
                first_name=FIRST_NAMES[(index * 3 + child * 5) % len(FIRST_NAMES)],
                last_name=surname,
                birth_date=date(2026 - age, 1 + index % 12, 1 + child),
                photo_consent=index % 5 != 0,
            ))
        parents = [families.ParentIn(
            name=f"{'Alex' if english else 'Rodič'} {surname}",
            email=f"family{index + 1}@families.example",
            phone=f"+420600000{index:03d}",
        )]
        body = families.FamilyIn(name=surname, language="en" if english else "cs",
                                 parents=parents, students=students)
        families.save_family(session, Family(id=sample_id(f"family-{index}")), body)


STEPS = [load_school, load_teachers, load_families]


def load(sessions) -> bool:
    """Load everything in one transaction. False when it is already there."""
    with sessions.begin() as session:
        if session.get(Building, sample_id("main")):
            return False
        for step in STEPS:
            step(session)
            session.flush()
    return True


def main() -> None:
    loaded = load(make_sessions(make_engine(os.environ["DATABASE_URL"])))
    print("Sample school data loaded." if loaded else "The sample school data is already there.")


if __name__ == "__main__":
    main()
