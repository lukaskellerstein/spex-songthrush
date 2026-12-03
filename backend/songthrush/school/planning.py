"""The rules of the weekly timetable, and the dated lessons that follow from it."""

from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from songthrush.common import clock
from songthrush.school import calendar
from songthrush.school.models import (
    Application,
    Building,
    Concert,
    ConcertItem,
    ConfirmationAnswer,
    ConfirmationRound,
    Family,
    FreedPlace,
    FreeTime,
    GroupCourse,
    Instrument,
    Lesson,
    LessonStudent,
    Place,
    Room,
    SchoolYear,
    Staff,
    Student,
    WeeklyLesson,
)

LENGTHS = (30, 45, 60)  # of an individual lesson, in minutes
TRAVEL_MINUTES = 30  # between two buildings
TRIAL_MINUTES = 30
OPEN = ("waiting", "offered")  # applications that still hold their trial lesson
PRAGUE = ZoneInfo("Europe/Prague")


def day_of(moment: float) -> date:
    return datetime.fromtimestamp(moment, PRAGUE).date()


def today() -> date:
    return day_of(clock.now())


def moment(day: date, clock_time: str) -> float:
    """When a Prague date and time is, as the clock counts."""
    at = datetime.strptime(clock_time, "%H:%M").time()
    return datetime.combine(day, at, PRAGUE).timestamp()


def minutes(clock_time: str) -> int:
    hours, rest = clock_time.split(":")
    return int(hours) * 60 + int(rest)


def clock_text(total: int) -> str:
    return f"{total // 60:02d}:{total % 60:02d}"


def term_span(year: SchoolYear, term: int) -> tuple[date, date]:
    if term == 1:
        return year.term1_start, year.term1_end
    return year.term2_start, year.term2_end


def age_on(born: date, day: date) -> int:
    return day.year - born.year - ((day.month, day.day) < (born.month, born.day))


def _refuse(rule: str, status: int = 422) -> HTTPException:
    return HTTPException(status, rule)


def places_of(db: Session, weekly_id: int) -> list[Place]:
    return list(db.scalars(select(Place).where(Place.weekly_id == weekly_id).order_by(Place.id)))


@dataclass
class Current:
    """A place of the term before the one that a confirmation round is for."""

    place: Place
    weekly: WeeklyLesson  # of the term before
    student: Student
    family: Family
    confirmed: bool | None  # none: not answered


def next_slot(round_: ConfirmationRound, weekly: WeeklyLesson) -> WeeklyLesson:
    """The same weekly time in the round's term, as a lesson that is not saved."""
    keys = ("weekday", "start", "end", "teacher_id", "room_id", "instrument_id", "group_id")
    values = {key: getattr(weekly, key) for key in keys}
    return WeeklyLesson(year=round_.year, term=round_.term, **values)


def _in_term_already(db: Session, slot: WeeklyLesson, student_id: int) -> bool:
    query = (
        select(Place.id)
        .join(WeeklyLesson, WeeklyLesson.id == Place.weekly_id)
        .where(
            Place.student_id == student_id,
            WeeklyLesson.year == slot.year,
            WeeklyLesson.term == slot.term,
            WeeklyLesson.weekday == slot.weekday,
            WeeklyLesson.start == slot.start,
            WeeklyLesson.teacher_id == slot.teacher_id,
            WeeklyLesson.instrument_id == slot.instrument_id,
            WeeklyLesson.group_id == slot.group_id,
        )
    )
    return db.scalar(query.limit(1)) is not None


def current_places(db: Session, round_: ConfirmationRound) -> list[Current]:
    """The places to confirm, with their answers. A family that leaves before the term
    starts is not asked. A student who is in the next term at that time counts as
    confirmed."""
    year = db.get(SchoolYear, round_.year)
    assert year is not None
    first = term_span(year, round_.term)[0]
    before = (round_.year, 1) if round_.term == 2 else (round_.year - 1, 2)
    answers = {
        (a.weekly_id, a.student_id): a.confirmed
        for a in db.scalars(
            select(ConfirmationAnswer).where(ConfirmationAnswer.round_id == round_.id)
        )
    }
    query = (
        select(Place, WeeklyLesson, Student, Family)
        .join(WeeklyLesson, WeeklyLesson.id == Place.weekly_id)
        .join(Student, Student.id == Place.student_id)
        .join(Family, Family.id == Student.family_id)
        .where(
            WeeklyLesson.year == before[0],
            WeeklyLesson.term == before[1],
            or_(Family.left_on.is_(None), Family.left_on >= first),
        )
        .order_by(Student.name, WeeklyLesson.weekday, WeeklyLesson.start, Place.id)
    )
    found = []
    for place, weekly, student, family in db.execute(query).all():
        confirmed = answers.get((weekly.id, student.id))
        if confirmed is None and _in_term_already(db, next_slot(round_, weekly), student.id):
            confirmed = True
        found.append(Current(place, weekly, student, family, confirmed))
    return found


def pending(db: Session, year: int, term: int, weekday: int) -> list[tuple[WeeklyLesson, int]]:
    """The (weekly time, student) held in this term until the confirmation date ends."""
    round_ = db.scalar(
        select(ConfirmationRound).where(
            ConfirmationRound.year == year,
            ConfirmationRound.term == term,
            ConfirmationRound.last_date >= today(),
        )
    )
    if round_ is None:
        return []
    return [
        (next_slot(round_, current.weekly), current.student.id)
        for current in current_places(db, round_)
        if current.confirmed is None and current.weekly.weekday == weekday
    ]


def _same_time(slot: WeeklyLesson, weekly: WeeklyLesson) -> bool:
    keys = ("weekday", "start", "teacher_id", "room_id", "instrument_id", "group_id")
    return all(getattr(slot, key) == getattr(weekly, key) for key in keys)


def pending_on(db: Session, weekly: WeeklyLesson) -> bool:
    """Somebody still has to confirm a place in this group meeting."""
    return weekly.group_id is not None and any(
        _same_time(slot, weekly)
        for slot, _ in pending(db, weekly.year, weekly.term, weekly.weekday)
    )


def check(
    db: Session,
    weekly: WeeklyLesson,
    student_ids: list[int],
    length_minutes: int | None,
    since: date | None = None,
    application_id: int | None = None,
    concerts: bool = True,
) -> None:
    """Refuse a weekly lesson that breaks a rule, and fill in its end.

    `weekly` may be new or changed; it is compared with every other lesson of its term,
    with the offered places that are held, and with the trial lessons from `since` (none:
    today) on. The application given does not count against itself.

    A concert on one of the lesson's days refuses it too, unless `concerts` is false (a
    time that is kept or was held: that day is then cancelled) or the group already meets.
    """
    with db.no_autoflush:
        concerts = concerts and meeting_like(db, weekly) is None
        _check(db, weekly, student_ids, length_minutes, since or today(), application_id, concerts)


def _teacher_and_room(db: Session, teacher_id: str, room_id: int) -> tuple[Staff, Room]:
    teacher, room = db.get(Staff, teacher_id), db.get(Room, room_id)
    if room is None or teacher is None or teacher.role != "teacher" or not teacher.active:
        raise _refuse("invalid")
    return teacher, room


def _check_place(
    db: Session,
    teacher: Staff,
    room: Room,
    weekday: int,
    start: str,
    end: str,
    instrument: Instrument | None,
) -> None:
    """The building is open, the teacher can teach there, and the room fits the instrument."""
    building = db.get(Building, room.building_id)
    assert building is not None  # a room always has its building
    if not any(
        h["weekday"] == weekday and h["opens"] <= start and end <= h["closes"]
        for h in building.hours
    ):
        raise _refuse("outside_opening_hours")
    if not any(
        h["building_id"] == building.id
        and h["weekday"] == weekday
        and h["start"] <= start
        and end <= h["end"]
        for h in teacher.hours
    ):
        raise _refuse("outside_teacher_hours")
    if instrument is not None:
        lacks = room_lacks(instrument, room)
        if lacks:
            raise _refuse(lacks)


def room_lacks(instrument: Instrument, room: Room) -> str | None:
    """The rule that the room breaks for lessons of this instrument."""
    if instrument.needs == "drums" and not room.drum_room:
        return "needs_drum_room"
    if instrument.needs == "piano" and not room.piano:
        return "needs_piano"
    return None


def _end(start: str, length: int) -> str:
    end = minutes(start) + length
    if end >= 24 * 60:
        raise _refuse("outside_opening_hours")
    return clock_text(end)


def _same_meeting(hold: Application, weekly: WeeklyLesson) -> bool:
    """The held place is in this very group meeting."""
    return weekly.group_id is not None and (
        hold.group_id,
        hold.offer_weekday,
        hold.offer_start,
        hold.offer_teacher_id,
        hold.offer_room_id,
    ) == (weekly.group_id, weekly.weekday, weekly.start, weekly.teacher_id, weekly.room_id)


def _holds(db: Session, year: int, term: int, weekday: int) -> list[Application]:
    query = select(Application).where(
        Application.status == "offered",
        Application.offer_year == year,
        Application.offer_term == term,
        Application.offer_weekday == weekday,
    )
    return list(db.scalars(query))


def holds_on(db: Session, weekly: WeeklyLesson) -> list[Application]:
    """The offered places that are held in this group meeting."""
    holds = _holds(db, weekly.year, weekly.term, weekly.weekday)
    return [hold for hold in holds if _same_meeting(hold, weekly)]


def held_slot(application: Application) -> WeeklyLesson:
    """The weekly time that an offer is for, as a lesson that is not saved."""
    return WeeklyLesson(
        year=application.offer_year,
        term=application.offer_term,
        weekday=application.offer_weekday,
        start=application.offer_start,
        end=application.offer_end,
        teacher_id=application.offer_teacher_id,
        room_id=application.offer_room_id,
        instrument_id=application.instrument_id,
        group_id=application.group_id,
    )


def meeting_like(db: Session, slot: WeeklyLesson) -> WeeklyLesson | None:
    """The saved group meeting at exactly this time, with this teacher, in this room."""
    if slot.group_id is None:
        return None
    return db.scalar(
        select(WeeklyLesson)
        .where(
            WeeklyLesson.year == slot.year,
            WeeklyLesson.term == slot.term,
            WeeklyLesson.weekday == slot.weekday,
            WeeklyLesson.start == slot.start,
            WeeklyLesson.teacher_id == slot.teacher_id,
            WeeklyLesson.room_id == slot.room_id,
            WeeklyLesson.group_id == slot.group_id,
        )
        .order_by(WeeklyLesson.id)
        .limit(1)
    )


def _check(
    db: Session,
    weekly: WeeklyLesson,
    student_ids: list[int],
    length_minutes: int | None,
    since: date,
    application_id: int | None,
    concerts: bool,
) -> None:
    year = db.get(SchoolYear, weekly.year)
    teacher, room = _teacher_and_room(db, weekly.teacher_id, weekly.room_id)
    students = [db.get(Student, key) for key in student_ids]
    if (
        year is None
        or len(set(student_ids)) != len(student_ids)
        or any(student is None for student in students)
        or (weekly.instrument_id is None) == (weekly.group_id is None)
    ):
        raise _refuse("invalid")

    instrument = group = None
    if weekly.group_id is not None:
        group = db.get(GroupCourse, weekly.group_id)
        if group is None:
            raise _refuse("invalid")
        length = group.length_minutes
    else:
        instrument = db.get(Instrument, weekly.instrument_id)
        if instrument is None or length_minutes not in LENGTHS or len(student_ids) != 1:
            raise _refuse("invalid")
        length = length_minutes
    weekly.end = _end(weekly.start, length)
    _check_place(db, teacher, room, weekly.weekday, weekly.start, weekly.end, instrument)

    holds = [
        hold
        for hold in _holds(db, weekly.year, weekly.term, weekly.weekday)
        if hold.id != application_id
    ]
    # Places that wait for confirmation are held. The same group meeting, or the same
    # student's own individual time, is no clash.
    own, foreign = set(), []
    for slot, student_id in pending(db, weekly.year, weekly.term, weekly.weekday):
        if _same_time(slot, weekly) and (group is not None or student_id in student_ids):
            own.add(student_id)
        else:
            foreign.append(_unconfirmed(slot, student_id))
    if group is not None:
        # Held places count as taken.
        joined = {hold.student_id for hold in holds if _same_meeting(hold, weekly)}
        count = len(joined | own | set(student_ids))
        if count > group.size_limit:
            raise _refuse("group_full")
        if count > room.size:
            raise _refuse("room_too_small")
        first_day = term_span(year, weekly.term)[0]
        for student in students:
            assert student is not None
            if not group.min_age <= age_on(student.birth_date, first_day) <= group.max_age:
                raise _refuse("wrong_age")

    others = foreign
    query = select(WeeklyLesson).where(
        WeeklyLesson.year == weekly.year,
        WeeklyLesson.term == weekly.term,
        WeeklyLesson.weekday == weekly.weekday,
    )
    if weekly.id is not None:
        query = query.where(WeeklyLesson.id != weekly.id)
    for other in db.scalars(query):
        taken = {place.student_id for place in places_of(db, other.id)}
        others.append(Busy(other.teacher_id, other.room_id, other.start, other.end, taken))
    others += [_held(hold) for hold in holds if not _same_meeting(hold, weekly)]

    first, last = term_span(year, weekly.term)
    trials = select(Application).where(
        Application.status.in_(OPEN),
        Application.trial_date >= max(first, since),
        Application.trial_date <= last,
    )
    others += [
        trial_busy(row)
        for row in db.scalars(trials)
        if row.id != application_id and row.trial_date.weekday() == weekly.weekday
    ]
    # Moved and make-up lessons are not at their weekly time.
    extra = select(Lesson).where(
        Lesson.status == "planned",
        or_(Lesson.moved_from.is_not(None), Lesson.makeup_for.is_not(None)),
        Lesson.date >= max(first, since),
        Lesson.date <= last,
    )
    others += [dated(db, row) for row in db.scalars(extra) if row.date.weekday() == weekly.weekday]
    free = select(FreeTime).where(FreeTime.date >= max(first, since), FreeTime.date <= last)
    others += [
        offered_time(row) for row in db.scalars(free) if row.date.weekday() == weekly.weekday
    ]
    if concerts:
        coming = select(Concert).where(Concert.date >= max(first, since), Concert.date <= last)
        for concert in db.scalars(coming):
            if concert.date.weekday() == weekly.weekday:
                others += concert_parts(db, concert)
    wanted = Busy(weekly.teacher_id, weekly.room_id, weekly.start, weekly.end, set(student_ids))
    _check_clashes(db, wanted, others)


@dataclass
class Busy:
    """A teacher, a room and students that are taken for a time span of one day."""

    teacher_id: str
    room_id: int
    start: str
    end: str
    students: set[int]


def _unconfirmed(slot: WeeklyLesson, student_id: int) -> Busy:
    return Busy(slot.teacher_id, slot.room_id, slot.start, slot.end, {student_id})


def _held(hold: Application) -> Busy:
    return Busy(
        hold.offer_teacher_id,
        hold.offer_room_id,
        hold.offer_start,
        hold.offer_end,
        {hold.student_id},
    )


def trial_busy(row: Application) -> Busy:
    return Busy(
        row.trial_teacher_id, row.trial_room_id, row.trial_start, row.trial_end, {row.student_id}
    )


def dated(db: Session, lesson: Lesson) -> Busy:
    query = select(LessonStudent.student_id).where(LessonStudent.lesson_id == lesson.id)
    students = set(db.scalars(query))
    return Busy(lesson.teacher_id, lesson.room_id, lesson.start, lesson.end, students)


def offered_time(row: FreeTime) -> Busy:
    """A free time for make-up lessons holds its teacher and room."""
    return Busy(row.teacher_id, row.room_id, row.start, row.end, set())


def program_of(db: Session, concert_id: int) -> list[ConcertItem]:
    query = select(ConcertItem).where(ConcertItem.concert_id == concert_id)
    return list(db.scalars(query.order_by(ConcertItem.position, ConcertItem.id)))


def concert_parts(db: Session, concert: Concert) -> list[Busy]:
    """What a concert takes: the hall with each teacher of the program, and its students."""
    items = program_of(db, concert.id)
    students = {item.student_id for item in items}
    # A program can lose its last piece when a family's data is deleted: the hall stays.
    teachers = sorted({item.teacher_id for item in items}) or [""]
    return [
        Busy(teacher, concert.room_id, concert.start, concert.end, students) for teacher in teachers
    ]


def _building_of(db: Session, room_id: int) -> int:
    room = db.get(Room, room_id)
    assert room is not None
    return room.building_id


def clash(db: Session, wanted: Busy, other: Busy) -> str | None:
    """The rule that the two break together."""
    # Minutes between the two; below zero they overlap.
    gap = max(
        minutes(other.start) - minutes(wanted.end), minutes(wanted.start) - minutes(other.end)
    )
    same_teacher = other.teacher_id == wanted.teacher_id
    if gap < 0:
        if same_teacher:
            return "teacher_busy"
        if other.room_id == wanted.room_id:
            return "room_busy"
        if wanted.students & other.students:
            return "student_busy"
    elif (
        same_teacher
        and gap < TRAVEL_MINUTES
        and _building_of(db, other.room_id) != _building_of(db, wanted.room_id)
    ):
        return "travel_time"
    return None


def _check_clashes(db: Session, wanted: Busy, others: list[Busy]) -> None:
    for other in others:
        if rule := clash(db, wanted, other):
            raise _refuse(rule, 409)


def check_trial(
    db: Session,
    year: SchoolYear,
    application: Application,
    day: date,
    start: str,
    teacher_id: str,
    room_id: int,
) -> str:
    """Refuse a trial lesson on a teaching day that clashes; give back when it ends.

    It is compared with the dated lessons, the held places and the other trials of the day.
    """
    teacher, room = _teacher_and_room(db, teacher_id, room_id)
    instrument = None
    if application.instrument_id is not None:
        instrument = db.get(Instrument, application.instrument_id)
    end = _end(start, TRIAL_MINUTES)
    _check_place(db, teacher, room, day.weekday(), start, end, instrument)

    wanted = Busy(teacher_id, room_id, start, end, {application.student_id})
    _check_day(db, year, day, wanted, application.id)
    return end


def _check_day(
    db: Session,
    year: SchoolYear,
    day: date,
    wanted: Busy,
    application_id: int | None = None,
) -> None:
    """Compare with the dated lessons, held places, trials, free times and concerts of one
    day."""
    lessons = select(Lesson).where(Lesson.date == day, Lesson.status == "planned")
    others = [dated(db, lesson) for lesson in db.scalars(lessons)]
    for term in (1, 2):
        first, last = term_span(year, term)
        if first <= day <= last:
            others += [
                _held(hold)
                for hold in _holds(db, year.year, term, day.weekday())
                if hold.id != application_id and hold.offer_starts_on <= day
            ]
            others += [
                _unconfirmed(slot, student_id)
                for slot, student_id in pending(db, year.year, term, day.weekday())
            ]
    trials = select(Application).where(Application.status.in_(OPEN), Application.trial_date == day)
    others += [trial_busy(row) for row in db.scalars(trials) if row.id != application_id]
    others += [
        offered_time(row) for row in db.scalars(select(FreeTime).where(FreeTime.date == day))
    ]
    for concert in db.scalars(select(Concert).where(Concert.date == day)):
        others += concert_parts(db, concert)
    _check_clashes(db, wanted, others)


def check_move(
    db: Session, weekly: WeeklyLesson, lesson: Lesson, day: date, start: str, room_id: int
) -> str:
    """Refuse a new time for a dated group lesson that breaks a rule; give back its end."""
    year = db.get(SchoolYear, weekly.year)
    assert year is not None
    first, last = term_span(year, weekly.term)
    if not first <= day <= last or day not in calendar.teaching_days(year):
        raise _refuse("no_teaching")
    teacher, room = _teacher_and_room(db, lesson.teacher_id, room_id)
    end = _end(start, minutes(lesson.end) - minutes(lesson.start))
    _check_place(db, teacher, room, day.weekday(), start, end, None)
    wanted = dated(db, lesson)
    if len(wanted.students) > room.size:
        raise _refuse("room_too_small")
    wanted.room_id, wanted.start, wanted.end = room_id, start, end
    _check_day(db, year, day, wanted)
    return end


def check_free_time(
    db: Session,
    year: SchoolYear,
    teacher_id: str,
    day: date,
    start: str,
    length: int,
    room_id: int,
) -> str:
    """Refuse a free time for make-up lessons that clashes; give back when it ends."""
    if length not in LENGTHS:
        raise _refuse("invalid")
    if day not in calendar.teaching_days(year):
        raise _refuse("no_teaching")
    teacher, room = _teacher_and_room(db, teacher_id, room_id)
    end = _end(start, length)
    _check_place(db, teacher, room, day.weekday(), start, end, None)
    _check_day(db, year, day, Busy(teacher_id, room_id, start, end, set()))
    return end


def check_booking(db: Session, year: SchoolYear, makeup: Lesson, student_id: int) -> None:
    """Refuse a make-up lesson that clashes. Its free time must be gone already."""
    wanted = Busy(makeup.teacher_id, makeup.room_id, makeup.start, makeup.end, {student_id})
    _check_day(db, year, makeup.date, wanted)


def _freed_like(slot: WeeklyLesson):
    return select(FreedPlace).where(
        FreedPlace.instrument_id == slot.instrument_id,
        FreedPlace.group_id == slot.group_id,
        FreedPlace.year == slot.year,
        FreedPlace.term == slot.term,
        FreedPlace.weekday == slot.weekday,
        FreedPlace.start == slot.start,
        FreedPlace.teacher_id == slot.teacher_id,
    )


def free(db: Session, slot: WeeklyLesson) -> None:
    """A place in this weekly time became free: the waiting list shows it."""
    year = db.get(SchoolYear, slot.year)
    assert year is not None
    if term_span(year, slot.term)[1] < today() or db.scalar(_freed_like(slot)):
        return
    keys = ("instrument_id", "group_id", "year", "term", "weekday", "start")
    values = {key: getattr(slot, key) for key in (*keys, "teacher_id", "room_id")}
    db.add(FreedPlace(**values))
    db.flush()


def take_freed(db: Session, slot: WeeklyLesson) -> None:
    for row in db.scalars(_freed_like(slot)):
        db.delete(row)


def lock_year(db: Session, year: int) -> SchoolYear | None:
    """Plan one change at a time in a school year, so that two cannot clash unseen."""
    return db.scalar(select(SchoolYear).where(SchoolYear.year == year).with_for_update())


def _blank(lesson: Lesson, row: LessonStudent) -> bool:
    """No note and no mark. An excuse for a lesson that has not begun does not hold the
    lesson where it is: it moves with the timetable."""
    if row.note:
        return False
    if row.mark is None:
        return True
    return row.excused_at is not None and moment(lesson.date, lesson.start) > clock.now()


def _untouched(db: Session, lesson: Lesson) -> bool:
    """Nobody has marked, noted, cancelled or moved it, it is no make-up lesson and no
    make-up lesson was booked for it."""
    if lesson.status != "planned" or lesson.moved_from or lesson.makeup_for:
        return False
    if db.scalar(select(Lesson.id).where(Lesson.makeup_for == lesson.id).limit(1)):
        return False
    rows = db.scalars(select(LessonStudent).where(LessonStudent.lesson_id == lesson.id))
    return all(_blank(lesson, row) for row in rows)


def lessons_of(db: Session, weekly_id: int) -> list[Lesson]:
    query = select(Lesson).where(Lesson.weekly_id == weekly_id)
    return list(db.scalars(query.order_by(Lesson.date, Lesson.start, Lesson.id)))


def _drop(db: Session, lesson: Lesson) -> None:
    for row in db.scalars(select(LessonStudent).where(LessonStudent.lesson_id == lesson.id)):
        db.delete(row)
    db.flush()
    db.delete(lesson)


def _set_students(db: Session, lesson: Lesson, places: list[Place]) -> None:
    wanted = [p.student_id for p in places if p.starts_on <= lesson.date]
    query = select(LessonStudent).where(LessonStudent.lesson_id == lesson.id)
    present = {row.student_id: row for row in db.scalars(query)}
    for student_id, row in present.items():
        if student_id not in wanted and _blank(lesson, row):
            db.delete(row)
    for student_id in wanted:
        if student_id not in present:
            db.add(LessonStudent(lesson_id=lesson.id, student_id=student_id, note=""))


def sync(db: Session, weekly: WeeklyLesson, since: date | None) -> None:
    """Make the dated lessons follow the weekly lesson, from `since` on (none: all).

    A weekly lesson has one dated lesson for every teaching day of its term on its
    weekday; an individual one only from the day its student starts. Lessons that
    someone has marked or changed stay as they are. Callers commit.
    """
    year = db.get(SchoolYear, weekly.year)
    assert year is not None
    db.flush()
    places = places_of(db, weekly.id)
    first, last = term_span(year, weekly.term)
    if weekly.instrument_id is not None and places:
        first = max(first, min(p.starts_on for p in places))
    wanted = {
        day
        for day in calendar.teaching_days(year)
        if first <= day <= last and day.weekday() == weekly.weekday
    }
    have = set()
    for lesson in lessons_of(db, weekly.id):
        if lesson.makeup_for:  # an extra lesson, not one of the weekly ones
            continue
        day = lesson.moved_from or lesson.date
        if since is not None and lesson.date < since:
            have.add(day)
            continue
        if _untouched(db, lesson):
            if day not in wanted:
                _drop(db, lesson)
                continue
            lesson.start, lesson.end = weekly.start, weekly.end
            lesson.teacher_id, lesson.room_id = weekly.teacher_id, weekly.room_id
        have.add(day)
        _set_students(db, lesson, places)
    for day in sorted(wanted - have):
        if since is not None and day < since:
            continue
        lesson = Lesson(
            weekly_id=weekly.id,
            date=day,
            start=weekly.start,
            end=weekly.end,
            teacher_id=weekly.teacher_id,
            room_id=weekly.room_id,
            status="planned",
        )
        db.add(lesson)
        db.flush()
        _set_students(db, lesson, places)


def calendar_changed(db: Session, year: SchoolYear) -> None:
    """The office changed the terms or breaks: no lesson stays on a day without teaching.

    Days that become teaching days get their lessons from today on.
    """
    db.flush()
    teaching = set(calendar.teaching_days(year))
    for time in db.scalars(select(FreeTime).where(FreeTime.year == year.year)):
        if time.date not in teaching:
            db.delete(time)
    for weekly in db.scalars(select(WeeklyLesson).where(WeeklyLesson.year == year.year)):
        first, last = term_span(year, weekly.term)
        for lesson in lessons_of(db, weekly.id):
            off = lesson.date not in teaching or not first <= lesson.date <= last
            if off and _untouched(db, lesson):
                _drop(db, lesson)
        sync(db, weekly, since=today())


def remove(db: Session, weekly: WeeklyLesson) -> None:
    lessons = lessons_of(db, weekly.id)
    if not all(_untouched(db, lesson) for lesson in lessons):
        raise _refuse("lesson_used", 409)
    for lesson in lessons:
        _drop(db, lesson)
    if places_of(db, weekly.id):
        free(db, weekly)
    for place in places_of(db, weekly.id):
        db.delete(place)
    db.flush()
    db.delete(weekly)
