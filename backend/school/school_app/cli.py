"""python -m school_app.cli sample-data | run-daily [--today YYYY-MM-DD]"""
import argparse
import random
import sys
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import select

from st_common import clock, sample
from st_common.db import init_db, session

from . import joining, publish, timetable
from .main import daily
from .models import (Application, Availability, Base, Break, Building, Child, Family, GroupCourse, Lesson,
                     Room, Slot, Teacher, Term)

H = 60
MAIN_HOURS = {str(d): [13 * H, 20 * H] for d in range(5)} | {"5": [9 * H, 13 * H]}
GARDEN_HOURS = {str(d): [14 * H, 19 * H] for d in range(4)}
# name, capacity, extras
MAIN_ROOMS = [
    ("Sál", 20, {"has_piano": True, "grand_piano": True, "is_hall": True}),
    ("Učebna 1", 4, {"has_piano": True}), ("Učebna 2", 4, {"has_piano": True}),
    ("Učebna 3", 12, {"has_piano": True}), ("Bicí", 4, {"drum_room": True}),
    ("Učebna 4", 12, {}), ("Učebna 5", 4, {}), ("Učebna 6", 4, {}),
]
GARDEN_ROOMS = [("Zahrada 1", 4, {"has_piano": True}), ("Zahrada 2", 4, {}), ("Zahrada 3", 12, {})]
TERMS = [("2026/27", 1, date(2026, 9, 1), date(2027, 1, 31)), ("2026/27", 2, date(2027, 2, 1), date(2027, 6, 30))]
BREAKS = [
    ("Podzimní prázdniny", date(2026, 10, 29), date(2026, 10, 30)),
    ("Vánoční prázdniny", date(2026, 12, 23), date(2027, 1, 3)),
    ("Pololetní prázdniny", date(2027, 1, 29), date(2027, 1, 29)),
    ("Jarní prázdniny", date(2027, 3, 8), date(2027, 3, 12)),
    ("Velikonoční prázdniny", date(2027, 3, 25), date(2027, 3, 25)),
]
# name cs, name en, kind, minutes, size, ages, weekday, start
GROUPS = [
    ("Hudební teorie 1", "Music theory 1", "theory", 45, 10, (6, 9), 0, 14 * H),
    ("Hudební teorie 2", "Music theory 2", "theory", 45, 10, (7, 11), 1, 14 * H),
    ("Hudební teorie 3", "Music theory 3", "theory", 45, 10, (8, 13), 2, 14 * H),
    ("Hudební teorie 4", "Music theory 4", "theory", 45, 10, (9, 99), 3, 14 * H),
    ("Skřivánci", "Little Songbirds", "songbirds", 45, 10, (4, 6), 1, 16 * H),
    ("Smyčcový soubor", "String ensemble", "ensemble", 60, 15, (8, 99), 4, 17 * H),
    ("Kytarový soubor", "Guitar ensemble", "ensemble", 60, 12, (8, 99), 4, 15 * H),
]
FIRST = ["Adéla", "Jakub", "Eliška", "Jan", "Tereza", "Tomáš", "Anna", "Matyáš", "Viktorie", "Vojtěch",
         "Sofie", "Adam", "Natálie", "Filip", "Karolína", "Dominik", "Emma", "Lukáš", "Julie", "Ondřej"]
SURNAMES = ["Novák", "Svoboda", "Novotný", "Dvořák", "Černý", "Procházka", "Kučera", "Veselý", "Horák",
            "Němec", "Pokorný", "Marek", "Pospíšil", "Hájek", "Jelínek", "Král", "Růžička", "Beneš",
            "Fiala", "Sedláček", "Doležal", "Zeman", "Kolář", "Navrátil", "Čermák", "Vaněk", "Urban",
            "Blažek", "Kříž", "Kovář"]
ENGLISH = [("Smith", "Oliver", "Grace"), ("Brown", "Harry", "Lily"), ("Walker", "Noah", "Mia"),
           ("Garcia", "Lucas", "Sara"), ("Muller", "Ben", "Lena"), ("Kim", "Joon", "Hana"),
           ("Rossi", "Marco", "Giulia"), ("Dubois", "Louis", "Chloe"), ("Jones", "Ethan", "Ruby"),
           ("Taylor", "Leo", "Ivy")]


class Plan:
    """A quick picture of the week, to place the sample lessons without clashes."""

    def __init__(self):
        self.taken = defaultdict(list)

    def free(self, weekday, start, end, teacher, room, children) -> bool:
        keys = [("t", teacher.id), ("r", room.id)] + [("c", c) for c in children]
        if any(a < end and start < b for k in keys for a, b, _ in self.taken[(weekday, *k)]):
            return False
        return all(building == room.building_id or end + 30 <= a or b + 30 <= start
                   for a, b, building in self.taken[(weekday, "t", teacher.id)])

    def take(self, weekday, start, end, teacher, room, children) -> None:
        for key in [("t", teacher.id), ("r", room.id)] + [("c", c) for c in children]:
            self.taken[(weekday, *key)].append((start, end, room.building_id))


def build(db) -> None:
    chance = random.Random(2026)
    main = Building(name="Hlavní budova", hours=MAIN_HOURS)
    garden = Building(name="Zahradní domek", hours=GARDEN_HOURS)
    db.add_all([main, garden])
    db.flush()
    rooms = []
    for building, wanted in ((main, MAIN_ROOMS), (garden, GARDEN_ROOMS)):
        for name, capacity, extra in wanted:
            room = Room(building_id=building.id, building=building, name=name, capacity=capacity, **extra)
            db.add(room)
            rooms.append(room)
    terms = []
    for year, number, start, end in TERMS:
        term = Term(school_year=year, number=number, start_date=start, end_date=end)
        db.add(term)
        db.flush()
        publish.term(db, term)
        terms.append(term)
    for name, start, end in BREAKS:
        db.add(Break(school_year="2026/27", name=name, start_date=start, end_date=end))
    db.flush()

    teachers = []
    for i, data in enumerate(sample.teachers()):
        teacher = db.get(Teacher, data["id"]) or Teacher(id=data["id"])
        teacher.name, teacher.email, teacher.phone = data["name"], data["email"], data["phone"]
        teacher.teaches, teacher.active = data["teaches"], True
        db.add(teacher)
        db.flush()
        publish.teacher(db, teacher)
        teachers.append(teacher)
        days = {0: [0, 2], 1: [1, 3]}.get(i % 5, range(5))  # some teach only two afternoons
        for weekday in days:
            db.add(Availability(teacher_id=teacher.id, building_id=main.id, weekday=weekday,
                                start_min=13 * H, end_min=20 * H))
        if i % 3 == 0:  # some teach in both buildings: Saturdays are in the main one
            for weekday in range(4):
                db.add(Availability(teacher_id=teacher.id, building_id=garden.id, weekday=weekday,
                                    start_min=14 * H, end_min=19 * H))
        if i % 4 == 0:
            db.add(Availability(teacher_id=teacher.id, building_id=main.id, weekday=5,
                                start_min=9 * H, end_min=13 * H))
    db.flush()

    term, plan = terms[0], Plan()

    def available(teacher, room, weekday, start, duration) -> bool:
        try:
            timetable.check_opening_hours(room, weekday, start, duration)
            timetable.check_availability(db, teacher, room, weekday, start, duration)
        except Exception:  # noqa: BLE001 - only "not possible here"
            return False
        return True

    group_slots = []
    for name_cs, name_en, kind, duration, size, ages, weekday, start in GROUPS:
        course = GroupCourse(name_cs=name_cs, name_en=name_en, kind=kind, duration=duration, capacity=size,
                             age_min=ages[0], age_max=ages[1])
        db.add(course)
        db.flush()
        teacher, room = next(
            (t, r) for t in teachers for r in rooms
            if kind in t.teaches and r.capacity >= size and available(t, r, weekday, start, duration)
            and plan.free(weekday, start, start + duration, t, r, []))
        plan.take(weekday, start, start + duration, teacher, room, [])
        slot = Slot(term_id=term.id, term=term, teacher_id=teacher.id, teacher=teacher, room_id=room.id,
                    room=room, weekday=weekday, start_min=start, duration=duration, group_course_id=course.id,
                    group_course=course, start_date=term.start_date)
        db.add(slot)
        db.flush()
        timetable.generate(db, slot)
        group_slots.append(slot)

    load = defaultdict(int)  # students per teacher, to share them out

    def individual(child, instrument, duration) -> bool:
        options = [(t, d, s) for t in teachers if instrument in t.teaches for d in range(6)
                   for s in range(9 * H, 20 * H, 15)]
        chance.shuffle(options)
        options.sort(key=lambda o: load[o[0].id])  # the teacher with the fewest students first
        for teacher, weekday, start in options:
            for room in rooms:
                if instrument == "drums" and not room.drum_room or instrument == "piano" and not room.has_piano:
                    continue
                if not plan.free(weekday, start, start + duration, teacher, room, [child.id]) \
                        or not available(teacher, room, weekday, start, duration):
                    continue
                plan.take(weekday, start, start + duration, teacher, room, [child.id])
                slot = Slot(term_id=term.id, term=term, teacher_id=teacher.id, teacher=teacher,
                            room_id=room.id, room=room, weekday=weekday, start_min=start, duration=duration,
                            instrument=instrument, start_date=term.start_date)
                db.add(slot)
                db.flush()
                joining.enrol(db, child, slot, term.start_date)
                load[teacher.id] += 1
                return True
        return False

    instruments = ["piano", "violin", "cello", "guitar", "flute", "drums", "singing"]
    count = 0
    for number in range(40):
        english = number % 7 == 3
        if english:
            surname, *names = ENGLISH[number // 7]
            parent = f"Alex {surname}"
        else:
            surname = SURNAMES[number % len(SURNAMES)]
            names = chance.sample(FIRST, 2)
            parent = f"{chance.choice(['Petr', 'Jana', 'Martin', 'Lucie'])} {surname}"
        family = Family(email=f"rodina{number + 1:02d}@priklad.example", parent_name=parent,
                        phone=f"+420 700 200 {number + 1:03d}", language="en" if english else "cs",
                        address=f"Ukázková {number + 1}, 602 00 Brno")
        db.add(family)
        db.flush()
        publish.family(db, family)
        for index in range(2 if number % 3 == 0 else 1):
            age = chance.randint(5, 15) if number % 13 else chance.randint(30, 66)
            child = Child(family=family, first_name=names[index], last_name=surname,
                          birth_date=date(2026 - age, chance.randint(1, 8), chance.randint(1, 28)),
                          photo_consent=chance.choice([True, True, False, None]))
            db.add(child)
            db.flush()
            publish.child(db, child)
            if age >= 6:
                count += individual(child, instruments[(number + index) % 7], chance.choice([30, 45, 45, 60]))
            for slot in group_slots:
                course = slot.group_course
                if course.age_min <= age <= course.age_max and (age < 6 or chance.random() < 0.18):
                    try:
                        joining.check_group_place(db, slot, child, term.start_date)
                    except Exception:  # noqa: BLE001 - full, or at the same time as another lesson
                        continue
                    joining.enrol(db, child, slot, term.start_date)
                    break

    # A few people at the door: new applications and a waiting list.
    for i, (first, instrument, status) in enumerate([
            ("Nela", "drums", "waiting"), ("Šimon", "drums", "waiting"), ("Ema", "piano", "waiting"),
            ("Radim", "violin", "new"), ("Klára", "singing", "new")]):
        db.add(Application(
            parent_name=f"Rodič {first}", email=f"zajemce{i + 1}@priklad.example", phone="+420 700 300 000",
            language="cs", first_name=first, last_name="Zájemce", birth_date=date(2016, 3, 1 + i),
            instrument=instrument, duration=45, preferred_times="úterý a čtvrtek po 16:00", experience="nic",
            status="new"))
        db.flush()
        if status == "waiting":
            app = db.scalar(select(Application).where(Application.email == f"zajemce{i + 1}@priklad.example"))
            joining.to_waiting_list(db, app)

    # The part of the term that has passed is marked in the attendance book, except the last week.
    limit = clock.today() - timedelta(days=7)
    for item in db.scalars(select(Lesson).where(Lesson.date < limit)).all():
        for a in item.attendances:
            a.mark = chance.choices(["attended", "excused", "not_excused"], [90, 7, 3])[0]
        item.marked_at = clock.at(item.date, item.start_min)
        publish.lesson(db, item)
    print(f"2 buildings, {len(rooms)} rooms, {len(teachers)} teachers, 40 families and the school year "
          f"2026/27 made ({count} individual students).")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["sample-data", "run-daily"])
    parser.add_argument("--today", type=date.fromisoformat)
    args = parser.parse_args()
    init_db(Base)
    with session() as db:
        if args.command == "sample-data":
            if db.scalar(select(Building.id).limit(1)):
                sys.exit("There is school data already; sample data was not loaded.")
            build(db)
        else:
            daily(db, args.today or clock.today())
            print("Done.")
        db.commit()


if __name__ == "__main__":
    main()
