"""Made-up school for trying the system: `./songthrush sample-data` (FR-049).

Everything is written through the same functions the screens use, so the timetable obeys
every rule. None of them sends a message to a family."""

import random
import sys
from datetime import date, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.families import ContactIn, FamilyIn, create_family
from app.db import publish, timetable
from app.db.models import (
    Availability,
    Building,
    ClosedDay,
    Course,
    Family,
    OpeningHours,
    Room,
    SchoolYear,
    Student,
    Teacher,
    Term,
)
from common.config import load_settings
from common.db import Database
from common.sample import TEACHERS, YEAR, sample_id, teacher_email
from common.web import ApiError

INSTRUMENT_NAMES = {
    "piano": ("Klavír", "Piano"),
    "violin": ("Housle", "Violin"),
    "cello": ("Violoncello", "Cello"),
    "guitar": ("Kytara", "Guitar"),
    "flute": ("Flétna", "Flute"),
    "drums": ("Bicí", "Drums"),
    "singing": ("Zpěv", "Singing"),
}
# key, Czech, English, level, minutes
GROUP_COURSES = [
    *[(f"theory{n}", f"Hudební nauka {n}", f"Music theory {n}", n, 45) for n in range(1, 5)],
    ("songbirds", "Zpěváčci", "Little Songbirds", None, 45),
    ("strings", "Smyčcový soubor", "String ensemble", None, 60),
    ("band", "Kapela", "Band", None, 60),
]
TERMS = [(1, date(2026, 9, 1), date(2027, 1, 31)), (2, date(2027, 2, 1), date(2027, 6, 30))]


def _span(first: date, last: date) -> list[date]:
    return [first + timedelta(days=n) for n in range((last - first).days + 1)]


def _holidays() -> list[tuple[date, str, str, str]]:
    public = [
        ((2026, 9, 28), "Den české státnosti", "Statehood Day"),
        ((2026, 10, 28), "Vznik Československa", "Independence Day"),
        ((2026, 11, 17), "Den boje za svobodu", "Freedom Day"),
        ((2026, 12, 24), "Štědrý den", "Christmas Eve"),
        ((2026, 12, 25), "1. svátek vánoční", "Christmas Day"),
        ((2026, 12, 26), "2. svátek vánoční", "St Stephen's Day"),
        ((2027, 1, 1), "Nový rok", "New Year"),
        ((2027, 3, 26), "Velký pátek", "Good Friday"),
        ((2027, 3, 29), "Velikonoční pondělí", "Easter Monday"),
        ((2027, 5, 1), "Svátek práce", "Labour Day"),
        ((2027, 5, 8), "Den vítězství", "Victory Day"),
        ((2027, 7, 5), "Cyril a Metoděj", "Saints Cyril and Methodius"),
        ((2027, 7, 6), "Mistr Jan Hus", "Jan Hus Day"),
    ]
    days = {date(*d): ("holiday", cs, en) for d, cs, en in public}
    breaks = [
        (_span(date(2026, 10, 29), date(2026, 10, 30)), "Podzimní prázdniny", "Autumn break"),
        (_span(date(2026, 12, 23), date(2027, 1, 3)), "Vánoční prázdniny", "Christmas break"),
        ([date(2027, 1, 29)], "Pololetní prázdniny", "Half-term day"),
        (_span(date(2027, 3, 8), date(2027, 3, 12)), "Jarní prázdniny", "Spring break"),
        ([date(2027, 3, 25)], "Velikonoční prázdniny", "Easter break"),
    ]
    for span, cs, en in breaks:
        for day in span:
            days.setdefault(day, ("break", cs, en))
    return [(day, *what) for day, what in sorted(days.items())]


def _buildings(session: Session) -> list[Room]:
    main = Building(id=sample_id("building", "main"), name="Hlavní budova")
    garden = Building(id=sample_id("building", "garden"), name="Zahradní dům")
    session.add_all([main, garden])
    session.flush()
    for weekday in range(5):
        session.add(
            OpeningHours(building_id=main.id, weekday=weekday, opens=time(13), closes=time(20))
        )
    session.add(OpeningHours(building_id=main.id, weekday=5, opens=time(9), closes=time(13)))
    for weekday in range(4):
        session.add(
            OpeningHours(building_id=garden.id, weekday=weekday, opens=time(14), closes=time(19))
        )
    # Main: 8 rooms, 4 with a piano (1 grand), 1 drum room, a hall for 20.
    rooms = [
        Room(
            building_id=main.id,
            name="Sál",
            capacity=20,
            has_piano=True,
            has_grand=True,
            is_hall=True,
        ),
        *[
            Room(building_id=main.id, name=f"Klavírní {n}", capacity=4, has_piano=True)
            for n in range(1, 4)
        ],
        Room(building_id=main.id, name="Bicí", capacity=3, is_drum_room=True),
        *[Room(building_id=main.id, name=f"Učebna {n}", capacity=10) for n in range(1, 4)],
        Room(building_id=garden.id, name="Zahrada 1", capacity=4, has_piano=True),
        Room(building_id=garden.id, name="Zahrada 2", capacity=10),
        Room(building_id=garden.id, name="Zahrada 3", capacity=6),
    ]
    session.add_all(rooms)
    session.flush()
    return rooms


def _calendar(session: Session) -> list[Term]:
    year = SchoolYear(id=sample_id("year", YEAR), label=YEAR)
    session.add(year)
    session.flush()
    terms = []
    for number, first, last in TERMS:
        term = Term(
            id=sample_id("term", number),
            school_year_id=year.id,
            number=number,
            first_day=first,
            last_day=last,
        )
        session.add(term)
        session.flush()
        publish.term_changed(session, term)
        terms.append(term)
    for day, kind, cs, en in _holidays():
        session.add(ClosedDay(school_year_id=year.id, day=day, kind=kind, name_cs=cs, name_en=en))
    session.flush()
    return terms


def _courses(session: Session) -> dict[object, Course]:
    found: dict[object, Course] = {}
    for instrument, (cs, en) in INSTRUMENT_NAMES.items():
        for minutes in (30, 45, 60):
            key = f"{instrument}{minutes}"
            found[(instrument, minutes)] = Course(
                id=sample_id("course", key),
                kind="individual",
                instrument=instrument,
                minutes=minutes,
                name_cs=f"{cs} {minutes} min",
                name_en=f"{en} {minutes} min",
            )
    for key, cs, en, level, minutes in GROUP_COURSES:
        found[key] = Course(
            id=sample_id("course", key),
            kind="group",
            level=level,
            minutes=minutes,
            name_cs=cs,
            name_en=en,
        )
    for course in found.values():
        session.add(course)
        session.flush()
        publish.course_changed(session, course)
    return found


def _teachers(session: Session, rooms: list[Room]) -> list[tuple[Teacher, str]]:
    main, garden = rooms[0].building_id, rooms[-1].building_id
    found = []
    for number, (name, teaches) in enumerate(TEACHERS):
        teacher = Teacher(
            id=sample_id("teacher", number), name=name, email=teacher_email(number), phone=""
        )
        session.add(teacher)
        session.flush()
        # Every third one also teaches in the garden house, on other days.
        for weekday in range(6):
            building = garden if number % 3 == 2 and weekday in (1, 3) else main
            session.add(
                Availability(
                    teacher_id=teacher.id,
                    building_id=building,
                    weekday=weekday,
                    starts=time(9) if weekday == 5 else time(13),
                    ends=time(13) if weekday == 5 else time(20),
                )
            )
        session.flush()
        publish.teacher_changed(session, teacher)
        found.append((teacher, teaches))
    return found


def _families(session: Session, count: int) -> list[Student]:
    random_ = random.Random(2026)
    surnames = "Bartoš Beneš Čech Doležal Fiala Hájek Jelínek Kolář Král Kříž".split()
    girls = "Anna Eliška Adéla Tereza Sofie Viktorie Nela Ema".split()
    boys = "Jakub Matyáš Adam Vojtěch Filip Lukáš Ondřej Tobiáš".split()
    students = []
    for n in range(count):
        surname = f"{surnames[n % 10]} {n + 1}"
        family = create_family(
            session,
            FamilyIn(
                language="cs" if n % 8 else "en",
                contacts=[
                    ContactIn(
                        name=f"Rodič {surname}",
                        email=f"family{n + 1}@sample.example.test",
                        phone="",
                    )
                ],
            ),
        )
        for _ in range(1 + (n % 3 == 0)):
            born = date(2008 + random_.randrange(13), 1 + random_.randrange(12), 15)
            student = Student(
                family_id=family.id,
                name=f"{random_.choice(girls + boys)} {surname}",
                birth_date=born,
            )
            session.add(student)
            students.append(student)
        session.flush()
        publish.family_changed(session, family)
    return students


def _slots(weekdays: range, first: int = 13, last: int = 20):
    for weekday in weekdays:
        for hour in range(first, last):
            for minute in (0, 30):
                yield weekday, time(hour, minute)


def _group(session, course, term, teachers, rooms, size, ages, start_day: int):
    for weekday, start in _slots(range(start_day, 5)):
        for teacher, teaches in teachers:
            if teaches != "group":
                continue
            for room in rooms:
                try:
                    return timetable.create_group(
                        session,
                        course=course,
                        term=term,
                        slot=timetable.Slot(teacher.id, room.id, start),
                        weekday=weekday,
                        size_limit=size,
                        min_age=ages[0],
                        max_age=ages[1],
                    )
                except ApiError:
                    continue
    raise RuntimeError(f"no time found for {course.name_en}")


def _individual(session, student, course, term, teachers, rooms, offset: int) -> bool:
    mine = [t for t, teaches in teachers if teaches == course.instrument]
    slots = list(_slots(range(5)))
    for step in range(len(slots)):
        weekday, start = slots[(offset * 7 + step) % len(slots)]
        teacher = mine[(offset + step) % len(mine)]
        for room in rooms:
            try:
                timetable.enrol_individual(
                    session,
                    student=student,
                    course=course,
                    term=term,
                    slot=timetable.Slot(teacher.id, room.id, start),
                    weekday=weekday,
                )
                return True
            except ApiError:
                continue
    return False


def load(session: Session, families: int = 40) -> dict[str, int]:
    rooms = _buildings(session)
    terms = _calendar(session)
    courses = _courses(session)
    teachers = _teachers(session, rooms)
    students = _families(session, families)
    term = terms[0]
    groups = {}
    for n, (key, *_) in enumerate(GROUP_COURSES):
        ages = (4, 6) if key == "songbirds" else (7, 19)
        groups[key] = _group(session, courses[key], term, teachers, rooms, 8, ages, n % 4)
    instruments = list(INSTRUMENT_NAMES)
    enrolled = joined = 0
    for n, student in enumerate(students):
        age = term.first_day.year - student.birth_date.year
        wanted: str | None
        if age <= 6:
            wanted = "songbirds"
        else:
            course = courses[(instruments[n % 7], (30, 45, 60)[n % 3])]
            enrolled += _individual(session, student, course, term, teachers, rooms, n)
            wanted = f"theory{1 + n % 4}" if n % 2 else None
        if wanted:
            try:
                timetable.enrol_group(session, student=student, group=groups[wanted])
                joined += 1
            except ApiError:
                pass  # full, too young or at the same time as the child's own lesson
    return {
        "families": families,
        "students": len(students),
        "teachers": len(teachers),
        "rooms": len(rooms),
        "individual_enrolments": enrolled,
        "group_places": joined,
    }


def main() -> int:
    db = Database(load_settings("school").database_url)
    with db.transaction() as session:
        for model in (Building, SchoolYear, Teacher, Family, Course):
            if session.scalar(select(model.id).limit(1)):
                print("The system already holds school data. Nothing was changed.")
                return 1
        counts = load(session)
    print("school:", ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in counts.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
