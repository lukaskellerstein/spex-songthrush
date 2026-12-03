"""Sample data, school's part (PRD D10): the year, buildings, prices, teachers' hours,
families, groups and the timetable. Run by scripts/sample-data.sh inside the school
container; it is in no production image.

    check    refuse a system that has families or any school setup
    load     everything in one transaction; prints "<families> <places>"

It goes through the service's own functions, so clash rules, events and ids are real. The
clock of this process alone stands in August 2026, so that places start with the first
term and its lessons exist from September.
"""

import logging
import re
import sys
import time
import uuid
from collections import Counter
from datetime import date, datetime, timedelta
from datetime import time as day_time

from sqlalchemy import func, select

from app import api, family_api, office_api, rules, timetable
from app.config import Settings
from app.models import Building, Course, Family, SchoolYear, Teacher
from songthrush_common import clock
from songthrush_common.auth import Principal
from songthrush_common.db import Database
from songthrush_common.errors import ApiError

NOW = datetime(2026, 8, 20, 10, 0, tzinfo=clock.PRAGUE)
START = date(2026, 9, 1)
TEACHER_EMAIL = re.compile(r"^ucitel(\d{2})@example\.com$")
TEACHERS = 22
BREAKS = (
    ("Podzimní prázdniny", "2026-10-29", "2026-10-30"),
    ("Vánoční prázdniny", "2026-12-23", "2027-01-03"),
    ("Pololetní prázdniny", "2027-01-29", "2027-01-29"),
    ("Jarní prázdniny", "2027-03-08", "2027-03-12"),
    ("Velikonoční prázdniny", "2027-03-25", "2027-03-25"),
)
# name, opening hours (weekdays, from, to), rooms (name, capacity, equipment)
BUILDINGS = (
    (
        "Hlavní budova",
        ((range(5), "13:00", "20:00"), ((5,), "09:00", "13:00")),
        (
            ("Sál", 20, ("grand_piano", "hall")),
            ("Klavírní 1", 3, ("piano",)),
            ("Klavírní 2", 3, ("piano",)),
            ("Klavírní 3", 3, ("piano",)),
            ("Bicí", 3, ("drum_kit",)),
            ("Učebna 1", 12, ()),
            ("Učebna 2", 10, ()),
            ("Učebna 3", 3, ()),
        ),
    ),
    (
        "Zahradní dům",
        ((range(4), "14:00", "19:00"),),
        (
            ("Zahradní 1", 4, ("piano",)),
            ("Zahradní 2", 8, ()),
            ("Zahradní 3", 3, ()),
        ),
    ),
)
INDIVIDUAL_PRICES = {"30": 5400, "45": 7800, "60": 10200}
# Czech name of a group course: price, size limit, youngest, oldest
GROUPS = {
    "Hudební teorie 1": (2900, 8, 6, 10),
    "Hudební teorie 2": (2900, 8, 8, 12),
    "Hudební teorie 3": (2900, 8, 10, 15),
    "Hudební teorie 4": (2900, 8, 12, 99),
    "Zpěváčci": (3200, 10, 4, 6),
    "Soubor 1": (2400, 12, 7, 14),
    "Soubor 2": (2400, 12, 12, 99),
}
# Teacher numbers by instrument.
TEACHES = {
    "piano": (1, 2, 3, 4, 5, 21),
    "violin": (6, 7, 8, 9, 22),
    "cello": (10, 11),
    "guitar": (12, 13, 14),
    "flute": (15, 16),
    "drums": (17, 18),
    "singing": (19, 20, 21),
}

# The families: (name, parent, [(child, age, [what they attend])]). "piano45" is an
# individual course, "g:<name>" a group; "wait:" and "new:" are applications without a
# place yet. A family without a name has an adult student, the parent.
FAMILIES = (
    ("Novákovi", "Jana Nováková", [
        ("Eliška Nováková", 9, ["piano45", "g:Hudební teorie 1"]),
        ("Matěj Novák", 5, ["g:Zpěváčci"])]),
    ("Dvořákovi", "Petr Dvořák", [("Adéla Dvořáková", 11, ["violin45", "g:Soubor 1"])]),
    ("Svobodovi", "Lenka Svobodová", [
        ("Tobiáš Svoboda", 13, ["drums45"]), ("Sofie Svobodová", 8, ["flute30"]),
        ("Ema Svobodová", 5, ["g:Zpěváčci"])]),
    ("Černých", "Ivana Černá", [("Vojtěch Černý", 10, ["guitar45"])]),
    ("Procházkovi", "Radek Procházka", [
        ("Natálie Procházková", 14, ["singing45", "g:Soubor 2"])]),
    ("Smith", "Sarah Smith", [
        ("Oliver Smith", 8, ["piano30"]), ("Amelia Smith", 6, ["g:Zpěváčci"])]),
    ("Kučerovi", "Monika Kučerová", [("Jáchym Kučera", 12, ["cello45", "g:Hudební teorie 2"])]),
    ("Veselých", "Pavel Veselý", [("Anežka Veselá", 7, ["violin30"])]),
    ("Horákovi", "Alena Horáková", [("Štěpán Horák", 15, ["guitar60", "g:Soubor 2"])]),
    ("Němcovi", "Karel Němec", [
        ("Viktorie Němcová", 9, ["piano45"]), ("Hugo Němec", 11, ["drums30"])]),
    ("Pokorných", "Dana Pokorná", [
        ("Rozálie Pokorná", 10, ["flute45", "g:Hudební teorie 2"])]),
    ("Brown", "James Brown", [("Lily Brown", 12, ["violin60"])]),
    ("Pospíšilovi", "Hana Pospíšilová", [("Kryštof Pospíšil", 8, ["cello30"])]),
    ("Hájkovi", "Milan Hájek", [("Julie Hájková", 13, ["singing60", "g:Hudební teorie 3"])]),
    ("Jelínkovi", "Eva Jelínková", [
        ("Antonín Jelínek", 6, ["g:Zpěváčci"]), ("Klára Jelínková", 10, ["piano45"])]),
    ("Králových", "Soňa Králová", [("Mikuláš Král", 14, ["drums60"])]),
    ("Růžičkovi", "Josef Růžička", [("Amálie Růžičková", 9, ["violin45"])]),
    ("Taylor", "Emma Taylor", [("Noah Taylor", 10, ["guitar30", "g:Soubor 1"])]),
    ("Fialovi", "Irena Fialová", [("Josefína Fialová", 11, ["piano60"])]),
    ("Sedláčkovi", "Robert Sedláček", [
        ("Šimon Sedláček", 7, ["drums30", "g:Hudební teorie 1"])]),
    ("Zemanovi", "Olga Zemanová", [
        ("Magdaléna Zemanová", 16, ["singing45", "g:Hudební teorie 4"])]),
    ("Kolářovi", "Aleš Kolář", [
        ("František Kolář", 9, ["flute30"]), ("Marie Kolářová", 12, ["cello45"]),
        ("Anna Kolářová", 7, ["piano30"])]),
    ("Navrátilovi", "Renata Navrátilová", [("Ondřej Navrátil", 13, ["guitar45"])]),
    ("Wilson", "Daniel Wilson", [("Grace Wilson", 8, ["violin30"])]),
    ("Čermákovi", "Marcela Čermáková", [("Dominik Čermák", 12, ["piano45", "g:Soubor 1"])]),
    ("Urbanovi", "Zdeněk Urban", [("Karolína Urbanová", 15, ["flute60", "g:Soubor 2"])]),
    ("Vaňkovi", "Petra Vaňková", [("Teodor Vaněk", 10, ["cello30"])]),
    ("Blažkovi", "Libor Blažek", [("Barbora Blažková", 6, ["g:Zpěváčci"])]),
    ("Křížovi", "Šárka Křížová", [
        ("Václav Kříž", 11, ["guitar30"]), ("Nela Křížová", 9, ["singing30"])]),
    ("Davies", "Laura Davies", [("Ethan Davies", 14, ["drums45"])]),
    ("Kopeckých", "Michal Kopecký", [("Laura Kopecká", 8, ["piano30"])]),
    ("Vlčkovi", "Ilona Vlčková", [("Matyáš Vlček", 13, ["violin45", "g:Hudební teorie 3"])]),
    ("Konečných", "David Konečný", [("Ella Konečná", 10, ["flute45"])]),
    ("Malých", "Gabriela Malá", [("Samuel Malý", 5, ["g:Zpěváčci"])]),
    ("Holubovi", "Stanislav Holub", [("Beáta Holubová", 12, ["wait:drums"])]),
    ("Johnson", "Michael Johnson", [("Chloe Johnson", 7, ["wait:piano"])]),
    ("Staňkovi", "Nikola Staňková", [("Vítek Staněk", 5, ["wait:g:Zpěváčci"])]),
    ("Marešovi", "Jiří Mareš", [("Zuzana Marešová", 9, ["new:violin"])]),
    ("Moravcovi", "Kamila Moravcová", [("Jonáš Moravec", 11, ["new:guitar"])]),
    (None, "Simona Bartošová", [("Simona Bartošová", 34, ["singing45"])]),
)
ENGLISH = {"Smith", "Brown", "Taylor", "Wilson", "Davies", "Johnson"}

OFFICE = Principal(id=uuid.UUID(int=0), role="office", name="sample data")


def refuse() -> None:
    sys.exit(
        "Refused: this system already has families or school setup. Sample data goes into "
        "an empty system only. Nothing was changed."
    )


def check(session) -> None:
    for model in (Family, SchoolYear, Building):
        if session.scalar(select(func.count()).select_from(model)):
            refuse()
    # The sample's own teachers may be there from a run that stopped half way.
    if any(not TEACHER_EMAIL.match(e) for e in session.scalars(select(Teacher.email))):
        refuse()


def wait_for_teachers(db: Database) -> None:
    deadline = time.monotonic() + 120
    while True:
        with db.session() as session:
            found = session.scalar(select(func.count()).select_from(Teacher))
        if found >= TEACHERS:
            return
        if time.monotonic() > deadline:
            sys.exit(f"error: only {found} of {TEACHERS} teachers have arrived")
        time.sleep(0.5)


def setup_year(session) -> dict:
    year = api.create_year(
        api.YearBody(
            name="2026/27",
            terms=[
                {"start": START, "end": date(2027, 1, 31)},
                {"start": date(2027, 2, 1), "end": date(2027, 6, 30)},
            ],
        ),
        session,
    )
    year_id = uuid.UUID(year["id"])
    for name, start, end in BREAKS:
        api.add_break(year_id, api.BreakBody(name=name, start=start, end=end), session)
    return year


def setup_buildings(session) -> dict:
    """Name -> {"id", "hours": {weekday: (from, to)}, "rooms": [(id, capacity, equipment)]}."""
    made = {}
    for name, hours, rooms in BUILDINGS:
        building = uuid.UUID(api.create_building(api.NewBuilding(name=name), session)["id"])
        opening = {day: (a, b) for days, a, b in hours for day in days}
        api.update_building(
            building,
            api.BuildingBody(
                name=name,
                hours=[{"weekday": d, "opens": a, "closes": b} for d, (a, b) in opening.items()],
            ),
            session,
        )
        entries = []
        for room, capacity, equipment in rooms:
            body = api.RoomBody(name=room, capacity=capacity, **dict.fromkeys(equipment, True))
            row = api.create_room(building, body, session)
            entries.append((uuid.UUID(row["id"]), body))
        made[name] = {"id": building, "hours": opening, "rooms": entries}
    return made


def setup_courses(session, year_id: uuid.UUID) -> dict:
    courses = list(session.scalars(select(Course).order_by(Course.position)))
    prices = {}
    for course in courses:
        if course.kind == "group":
            amount, size, youngest, oldest = GROUPS[course.name_cs]
            api.update_course(
                course.id,
                api.CourseBody(
                    name_cs=course.name_cs,
                    name_en=course.name_en,
                    minutes=course.minutes,
                    size_limit=size,
                    min_age=youngest,
                    max_age=oldest,
                ),
                session,
            )
            prices[course.id] = amount
    api.set_prices(
        year_id,
        api.PricesBody(individual=INDIVIDUAL_PRICES, groups=prices),
        session,
    )
    return {
        (c.name_cs if c.kind == "group" else f"{c.instrument}{c.minutes}"): c for c in courses
    }


def setup_teachers(session, buildings: dict) -> dict:
    """Number -> (id, [(building, weekday)]); everyone teaches some afternoons."""
    teachers = {}
    for teacher in session.scalars(select(Teacher).order_by(Teacher.email)):
        number = int(TEACHER_EMAIL.match(teacher.email).group(1))
        instruments = [code for code, numbers in TEACHES.items() if number in numbers]
        api.set_instruments(teacher.id, api.InstrumentsBody(instruments=instruments), session)
        # Two afternoons; every third teacher a third one.
        days = [number % 5, (number + 2) % 5]
        if number % 3 == 0 or number >= 21:
            days.append((number + 4) % 5)
        slots = [("Hlavní budova", day) for day in days]
        # Some teach in the garden house on one of their days (not the drummers).
        if number % 4 == 1 and number not in TEACHES["drums"]:
            day = next((d for d in days if d < 4), None)
            if day is not None:
                slots[days.index(day)] = ("Zahradní dům", day)
        if number % 5 == 2:
            slots.append(("Hlavní budova", 5))
        api.set_availability(
            teacher.id,
            api.AvailabilityBody.model_validate(
                {
                    "availability": [
                        {
                            "building_id": buildings[name]["id"],
                            "weekday": day,
                            "from": buildings[name]["hours"][day][0],
                            "to": buildings[name]["hours"][day][1],
                        }
                        for name, day in slots
                    ]
                }
            ),
            session,
            principal=OFFICE,
        )
        teachers[number] = (teacher.id, slots)
    return teachers


class Planner:
    """Finds a free teacher, room and time by trying: the service's own rules decide."""

    def __init__(self, buildings: dict, teachers: dict) -> None:
        self.buildings = buildings
        self.teachers = teachers
        self.load = Counter({number: 0 for number in teachers})

    def places(self, numbers, course, minutes: int):
        needs = timetable.Needs(course.kind, course.instrument, course.size_limit)
        for number in sorted(numbers, key=lambda n: (self.load[n], n)):
            teacher, slots = self.teachers[number]
            for name, weekday in slots:
                building = self.buildings[name]
                opens, closes = (day_time.fromisoformat(t) for t in building["hours"][weekday])
                moment = datetime.combine(START, opens)
                last = datetime.combine(START, closes) - timedelta(minutes=minutes)
                while moment <= last:
                    for room, equipment in building["rooms"]:
                        if rules.room_suits(needs, equipment):
                            yield number, teacher, room, weekday, moment.time()
                    moment += timedelta(minutes=15)

    def take(self, numbers, course, attempt):
        for number, teacher, room, weekday, start in self.places(numbers, course, course.minutes):
            try:
                result = attempt(teacher, room, weekday, start)
            except ApiError:
                continue
            self.load[number] += 1
            return result
        raise RuntimeError(f"no free time for {course.name_cs}")


def setup_groups(session, planner: Planner, courses: dict, term_id: uuid.UUID) -> dict:
    groups = {}
    for position, name in enumerate(GROUPS):
        course = courses[name]
        # Each group on its own weekday where it can be, so that nobody's two collide.
        def attempt(teacher, room, weekday, start):
            if weekday != position % 5 or start < day_time(16, 0):
                raise ApiError(409, "teacher_busy", "another time")
            body = office_api.GroupSlotBody(
                course_id=course.id,
                term_id=term_id,
                teacher_id=teacher,
                room_id=room,
                weekday=weekday,
                start=start,
            )
            return office_api.create_group(body, session)

        row = planner.take(planner.teachers, course, attempt)
        groups[name] = uuid.UUID(row["id"])
    return groups


def attend(session, planner, courses, groups, family_id, student_id, what: str) -> int:
    """One application and, unless it waits or is new, an accepted place. Returns 1 for a
    place."""
    state, wanted = "", what
    if what.startswith(("wait:", "new:")):
        state, wanted = what.split(":", 1)
    group = wanted.removeprefix("g:") if wanted.startswith("g:") else None
    if group:
        wishes = {"course_id": courses[group].id}
    elif state:
        wishes = {"instrument": wanted, "minutes": 45, "days": [0, 2]}
    else:
        wishes = {"instrument": courses[wanted].instrument, "minutes": courses[wanted].minutes}
    application = uuid.UUID(
        office_api.add_application(
            family_id, office_api.NewApplication(student_id=student_id, **wishes), session
        )["id"]
    )
    if state == "wait":
        office_api.queue(application, session)
    if state:
        return 0

    def offer(body: dict) -> dict:
        return office_api.offer_place(
            application, office_api.OfferBody(start_date=START, **body), session
        )

    if group:
        row = offer({"group_id": groups[group]})
    else:
        course = courses[wanted]
        row = planner.take(
            TEACHES[course.instrument],
            course,
            lambda teacher, room, weekday, start: offer(
                {
                    "course_id": course.id,
                    "teacher_id": teacher,
                    "room_id": room,
                    "weekday": weekday,
                    "start": start,
                }
            ),
        )
    parent = Principal(id=uuid.UUID(int=0), role="parent", name="sample", family_id=family_id)
    family_api.accept_offer(uuid.UUID(row["offer"]["id"]), session, principal=parent)
    return 1


def setup_families(session, planner, courses, groups) -> int:
    places = 0
    for number, (name, parent, children) in enumerate(FAMILIES, start=1):
        language = "en" if name in ENGLISH else "cs"
        family = office_api.add_family(
            office_api.FamilyBody(
                name=name or parent,
                parent_name=parent,
                email=f"rodina{number:02}@example.com",
                phone=f"+420 600 000 {number:03}",
                language=language,
                address=f"Ukázková {number}, 602 00 Brno",
            ),
            session,
        )
        family_id = uuid.UUID(family["family"]["id"])
        for position, (child, age, attends) in enumerate(children):
            student = office_api.add_child(
                family_id,
                office_api.NewChild(
                    name=child,
                    birth_date=date(2026 - age, 3, 1 + (number + position) % 27),
                    adult_self=name is None,
                    photo_consent=number % 3 != 0,
                ),
                session,
            )
            # Groups first: their times are fixed, individual lessons go around them.
            for what in sorted(attends, key=lambda a: not a.startswith("g:")):
                places += attend(
                    session, planner, courses, groups, family_id, uuid.UUID(student["id"]), what
                )
    return places


def load(db: Database) -> None:
    wait_for_teachers(db)
    with clock.freeze(NOW), db.session() as session:
        timetable.lock(session)
        check(session)
        year = setup_year(session)
        buildings = setup_buildings(session)
        courses = setup_courses(session, uuid.UUID(year["id"]))
        teachers = setup_teachers(session, buildings)
        planner = Planner(buildings, teachers)
        groups = setup_groups(session, planner, courses, uuid.UUID(year["terms"][0]["id"]))
        places = setup_families(session, planner, courses, groups)
    print(len(FAMILIES), places)


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    database = Database(Settings().database_url)
    if sys.argv[1] == "check":
        with database.session() as current:
            check(current)
    elif sys.argv[1] == "load":
        load(database)
    else:
        sys.exit("usage: check | load")
