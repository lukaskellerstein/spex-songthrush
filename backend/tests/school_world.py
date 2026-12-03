"""A small made-up school used by the school tests. Today starts at 20 August 2026."""
from datetime import date, datetime, time, timedelta

from sqlalchemy import select

from st_common import clock, events
from st_school import calendar, joining, lessons, models, people, setup

D = date
T = time
TUE, WED, THU = 1, 2, 3


def at(day: date, hour=12, minute=0):
    clock.freeze(datetime.combine(day, time(hour, minute)))


class World:
    def __init__(self, s):
        self.s = s
        at(D(2026, 8, 20))
        main = setup.building(s, "Main")
        garden = setup.building(s, "Garden")
        for b in (main, garden):
            for wd in range(6):
                setup.hours(s, b.id, wd, T(9), T(20))
        self.piano = setup.room(s, main.id, "P1", capacity=3, has_piano=True)
        self.drums = setup.room(s, main.id, "Drums", capacity=3, drum_room=True)
        self.hall = setup.room(s, main.id, "Hall", capacity=20, has_piano=True, is_hall=True)
        self.garden = setup.room(s, garden.id, "G1", capacity=8, has_piano=True)
        self.year = calendar.create_year(
            s, "2026/27", (D(2026, 9, 1), D(2027, 1, 31)), (D(2027, 2, 1), D(2027, 6, 30)))
        for a, b, name in [(D(2026, 10, 29), D(2026, 10, 30), "podzim"), (D(2026, 12, 23), D(2027, 1, 3), "Vánoce"),
                           (D(2027, 1, 29), D(2027, 1, 29), "pololetí"), (D(2027, 3, 8), D(2027, 3, 12), "jaro"),
                           (D(2027, 3, 25), D(2027, 3, 25), "Velikonoce")]:
            calendar.add_day_off(s, self.year.id, a, b, name)
        self.t1, self.t2 = calendar.terms(s, self.year.id)
        self.piano_course = setup.course(s, kind="individual", instrument="piano", name_cs="Klavír", name_en="Piano")
        self.drum_course = setup.course(s, kind="individual", instrument="drums", name_cs="Bicí", name_en="Drums")
        self.theory = setup.course(s, kind="group", name_cs="Nauka 1", name_en="Theory 1", duration=45, capacity=3,
                                   age_min=7, age_max=12, price_code="theory")
        self.anna = self.teacher("t-anna", "Anna", main, garden)
        self.boris = self.teacher("t-boris", "Boris", main, garden)

    def teacher(self, id, name, *buildings):
        t = models.Teacher(id=id, name=name, email=f"{id}@example.com", active=True)
        self.s.add(t)
        self.s.flush()
        for b in buildings:
            for wd in range(6):
                people.add_availability(self.s, t.id, b.id, wd, T(9), T(20))
        return t

    def apply(self, email="jana@example.com", child="Eliska", course=None, birth=D(2017, 5, 1), duration=45):
        course = course or self.piano_course
        return joining.apply(self.s, parent_name=email.split("@")[0], email=email, phone="777", language="cs",
                             child_name=child, birth_date=birth, course_id=course.id,
                             duration=duration if course.kind == "individual" else None,
                             preferred="Tue", experience="")

    def offer(self, app, weekday=TUE, start=T(15), teacher=None, room=None, starts=None, term=None):
        return joining.offer_individual(
            self.s, app.id, term_id=(term or self.t1).id, teacher_id=(teacher or self.anna).id,
            room_id=(room or self.piano).id, weekday=weekday, start=start, starts=starts)

    def enrol(self, **kw):
        keys = ("email", "child", "course", "birth", "duration")
        app = self.apply(**{k: kw.pop(k) for k in keys if k in kw})
        e = self.offer(app, **kw)
        joining.accept(self.s, e.id)
        return e

    def parts(self, enrolment):
        return lessons.participants_of(self.s, enrolment.id)

    def events(self, type_):
        self.s.flush()
        rows = self.s.scalars(select(events.Outbox).where(events.Outbox.type == type_).order_by(events.Outbox.id))
        return [r.payload for r in rows]
