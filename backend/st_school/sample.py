"""A made-up school like the one in IDEA.md. Run only by `./songthrush sample-data`."""
import random
import sys
from datetime import date, datetime, time, timedelta

from sqlalchemy import select

from st_common import clock
from st_common.app import database_from_env
from st_common.errors import ApiError
from st_common.sample_ids import TEACHERS, TERMS, YEAR, sid, teacher_email, teacher_id

from . import calendar, joining, lessons, models, people, setup

D = date
BREAKS = [(D(2026, 10, 29), D(2026, 10, 30), "Podzimní prázdniny"), (D(2026, 12, 23), D(2027, 1, 3), "Vánoční prázdniny"),
          (D(2027, 1, 29), D(2027, 1, 29), "Pololetní prázdniny"), (D(2027, 3, 8), D(2027, 3, 12), "Jarní prázdniny"),
          (D(2027, 3, 25), D(2027, 3, 25), "Velikonoční prázdniny")]
INSTRUMENTS = [("piano", "Klavír", "Piano"), ("violin", "Housle", "Violin"), ("cello", "Violoncello", "Cello"),
               ("guitar", "Kytara", "Guitar"), ("flute", "Flétna", "Flute"), ("drums", "Bicí", "Drums"),
               ("singing", "Zpěv", "Singing")]
SURNAMES = ("Novák Svoboda Novotný Dvořák Černý Procházka Kučera Veselý Horák Němec Pokorný Marek Pospíšil Hájek "
            "Jelínek Král Růžička Beneš Fiala Sedláček Doležal Zeman Kolář Navrátil Čermák Urban Vaněk Blažek Kříž "
            "Kovář Bartoš Vlček Polák Musil Kopecký Šimek Konečný Smith Brown Taylor").split()
FIRST = ("Eliška Anna Adéla Tereza Sofie Viktorie Ema Karolína Natálie Julie Jakub Jan Tomáš Adam Matyáš Filip "
         "Vojtěch Lukáš Matěj Ondřej").split()


def load(s, today: date | None = None) -> None:
    if s.scalar(select(models.Building.id).limit(1)):
        raise SystemExit("The database already has data. Sample data is only for an empty system.")
    today = today or clock.today()
    rnd = random.Random(7)
    before_term = datetime(2026, 8, 20, 12)
    clock.freeze(before_term)
    try:
        main = setup.building(s, "Hlavní budova", id=sid("main"))
        garden = setup.building(s, "Zahradní domek", id=sid("garden"))
        for wd in range(5):
            setup.hours(s, main.id, wd, time(13), time(20))
        setup.hours(s, main.id, 5, time(9), time(13))
        for wd in range(4):
            setup.hours(s, garden.id, wd, time(14), time(19))
        rooms = [setup.room(s, main.id, "Sál", capacity=20, has_piano=True, grand_piano=True, is_hall=True)]
        rooms += [setup.room(s, main.id, f"Klavírní {i}", capacity=4, has_piano=True) for i in (1, 2, 3)]
        rooms.append(setup.room(s, main.id, "Bicí", capacity=4, drum_room=True))
        rooms += [setup.room(s, main.id, f"Učebna {i}", capacity=n) for i, n in ((1, 10), (2, 8), (3, 4))]
        rooms.append(setup.room(s, garden.id, "Zahradní klavírní", capacity=4, has_piano=True))
        rooms += [setup.room(s, garden.id, f"Zahradní {i}", capacity=8) for i in (1, 2)]

        calendar.create_year(s, "2026/27", (D(2026, 9, 1), D(2027, 1, 31)), (D(2027, 2, 1), D(2027, 6, 30)),
                             id=YEAR, term_ids=TERMS)
        for a, b, name in BREAKS:
            calendar.add_day_off(s, YEAR, a, b, name)
        term = calendar.get_term(s, TERMS[0])

        courses = {key: setup.course(s, kind="individual", instrument=key, name_cs=cs, name_en=en)
                   for key, cs, en in INSTRUMENTS}
        groups = [setup.course(s, kind="group", name_cs=f"Hudební nauka {n}", name_en=f"Music theory {n}",
                               duration=45, capacity=8, age_min=5 + n, age_max=10 + n * 2, price_code="theory")
                  for n in (1, 2, 3, 4)]
        groups.append(setup.course(s, kind="group", name_cs="Zpěváčci", name_en="Little Songbirds", duration=45,
                                   capacity=8, age_min=4, age_max=6, price_code="songbirds"))
        groups += [setup.course(s, kind="group", name_cs=cs, name_en=en, duration=60, capacity=10, age_min=8,
                                age_max=99, price_code="ensemble")
                   for cs, en in (("Smyčcový soubor", "String ensemble"), ("Kytarový soubor", "Guitar ensemble"))]

        for i, (name, _) in enumerate(TEACHERS):
            # identity's events may have brought the teacher here already
            if s.get(models.Teacher, teacher_id(i)) is None:
                s.add(models.Teacher(id=teacher_id(i), name=name, email=teacher_email(i)))
                s.flush()
            for building, days in ((main, range(5)), (garden, range(4))):
                if building is garden and i % 3:
                    continue
                for wd in days:
                    people.add_availability(s, teacher_id(i), building.id, wd, time(13), time(20))

        def attempt(fn):
            try:
                with s.begin_nested():
                    return fn()
            except ApiError:
                return None

        times = [(wd, time(h, m)) for wd in range(5) for h in range(14, 19) for m in (0, 45)]

        def place(make):
            rnd.shuffle(times)
            for wd, start in times:
                for room in rnd.sample(rooms, len(rooms)):
                    if result := attempt(lambda: make(wd, start, room)):
                        return result
            raise RuntimeError("sample data does not fit the timetable")

        theory_teachers = [i for i, (_, what) in enumerate(TEACHERS) if what == "theory"]
        group_slots = {}
        for n, course in enumerate(groups):
            teacher = theory_teachers[n % len(theory_teachers)]
            group_slots[course.id] = place(lambda wd, start, room: joining.create_group_slot(
                s, course.id, term.id, teacher_id(teacher), room.id, wd, start))

        def apply(family, child, born, course, duration=None):
            return joining.apply(s, parent_name=family.name, email=family.email, phone=family.phone,
                                 language=family.language, child_name=child, birth_date=born, course_id=course.id,
                                 duration=duration, preferred="odpoledne", experience="")

        families = []
        for n, surname in enumerate(SURNAMES):
            families.append(people.create_family(
                s, f"{surname} {rnd.choice(FIRST)}", f"parent{n + 1}@example.com", f"+420 600 000 {n:03d}",
                "en" if surname in ("Smith", "Brown", "Taylor") else "cs", id=sid(f"family-{n}")))
        by_instrument: dict[str, list[int]] = {}
        for i, (_, what) in enumerate(TEACHERS):
            by_instrument.setdefault(what, []).append(i)
        for n, family in enumerate(families):
            for k in range(2 if n % 3 == 0 else 1):
                born = D(rnd.randint(2011, 2018), rnd.randint(1, 12), rnd.randint(1, 28))
                child = f"{FIRST[(n * 2 + k) % len(FIRST)]} {family.name.split()[0]}"
                key = INSTRUMENTS[(n + k) % len(INSTRUMENTS)][0]
                duration = rnd.choice((30, 45, 45, 60))
                application = apply(family, child, born, courses[key], duration)
                teacher = rnd.choice(by_instrument[key])
                enrolment = place(lambda wd, start, room: joining.offer_individual(
                    s, application.id, term_id=term.id, teacher_id=teacher_id(teacher), room_id=room.id,
                    weekday=wd, start=start))
                joining.accept(s, enrolment.id)
                age = 2026 - born.year
                for course in groups[:4]:
                    if course.age_min <= age <= course.age_max and rnd.random() < 0.4:
                        theory = apply(family, child, born, course)
                        if e := attempt(lambda: joining.offer_group(s, theory.id, group_slots[course.id].id)):
                            joining.accept(s, e.id)
                        break
        for n, (key, born) in enumerate((("piano", D(2017, 3, 3)), ("piano", D(2016, 9, 9)), ("drums", D(2014, 1, 1)))):
            joining.wait(s, apply(families[n + 5], f"Čekatel {n + 1}", born, courses[key], 45).id)
        apply(families[20], "Nový Zájemce", D(2018, 6, 6), courses["violin"], 30)

        # Everything before today counts as taught, so that pay and numbers have something to show.
        clock.freeze(None)
        past = s.execute(select(models.Participant, models.Lesson)
                         .join(models.Lesson, models.Lesson.id == models.Participant.lesson_id)
                         .where(models.Lesson.date < today, models.Lesson.state == "scheduled"))
        touched = {}
        for participant, lesson in past:
            participant.mark = "attended"
            touched[lesson.id] = lesson
        for lesson in touched.values():
            lessons.publish(s, lesson)
    finally:
        clock.freeze(None)


if __name__ == "__main__":
    db = database_from_env(models.Base)
    with db.session() as session:
        if "--check" in sys.argv:
            if session.scalar(select(models.Building.id).limit(1)):
                sys.exit("The database already has data. Sample data is only for an empty system.")
        else:
            load(session)
            print("Sample school loaded.")
