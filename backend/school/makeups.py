"""Make-up lessons for missed individual lessons, and money back when none took place."""

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from common import clock
from common.auth import Principal, require
from common.events import publish
from common.service import get_session
from common.web import fail, found
from school import attendance, families, joining, notify, timetable
from school.models import (
    Course,
    Family,
    Lesson,
    LessonStudent,
    MoneyBack,
    Place,
    Right,
    Room,
    Student,
    Teacher,
    Term,
)
from school.times import TimeOfDay, moment
from school.views import lessons_out, student_name

router = APIRouter()
teaching = require("director", "office", "teacher")
parent_only = require("parent")
Day = date


def course_of(session: Session, lesson: Lesson) -> Course:
    return found(session, Course, lesson.course_id)


def right_for(session: Session, lesson_id: str, student_id: str) -> Right | None:
    return session.scalar(
        select(Right).where(Right.origin_lesson_id == lesson_id, Right.student_id == student_id)
    )


def booked_on(session: Session, lesson_id: str) -> Right | None:
    return session.scalar(select(Right).where(Right.makeup_lesson_id == lesson_id))


def missed(session: Session, lesson: Lesson) -> bool:
    """Only a regular individual lesson can give a right."""
    return lesson.kind == "regular" and course_of(session, lesson).kind == "individual"


def grant(session: Session, lesson: Lesson, entry: LessonStudent, reason: str) -> None:
    assert entry.place_id
    session.add(
        Right(
            student_id=entry.student_id, teacher_id=lesson.teacher_id, course_id=lesson.course_id,
            term_id=lesson.term_id, minutes=lesson.minutes, origin_lesson_id=lesson.id,
            place_id=entry.place_id, reason=reason,
        )
    )
    session.flush()


def excused_right(session: Session, lesson: Lesson, entry: LessonStudent) -> None:
    """One make-up for an excused lesson, per course and term."""
    used = session.scalar(
        select(Right.id).where(
            Right.student_id == entry.student_id, Right.course_id == lesson.course_id,
            Right.term_id == lesson.term_id, Right.reason == "excused",
        )
    )
    if used is None and right_for(session, lesson.id, entry.student_id) is None:
        grant(session, lesson, entry, "excused")


def after_cancel(session: Session, lesson: Lesson) -> None:
    by = lesson.status.removeprefix("cancelled_")
    if lesson.kind == "makeup":
        right = booked_on(session, lesson.id)
        if right:  # the right remains
            right.status, right.makeup_lesson_id = "open", None
        return
    if not missed(session, lesson):
        return
    for entry in attendance.entries(session, lesson.id):
        if not entry.place_id or session.get_one(Place, entry.place_id).status == "held":
            continue
        right = right_for(session, lesson.id, entry.student_id)
        if right:  # excused first, then cancelled: the cancellation counts
            right.reason = by
        else:
            grant(session, lesson, entry, by)


def after_restore(session: Session, lesson: Lesson) -> None:
    if lesson.kind == "makeup":
        for entry in attendance.entries(session, lesson.id):
            right = session.scalar(
                select(Right).where(
                    Right.student_id == entry.student_id, Right.course_id == lesson.course_id,
                    Right.term_id == lesson.term_id, Right.status == "open",
                )
            )
            if right is None:
                raise fail("makeup_exists")
            right.status, right.makeup_lesson_id = "booked", lesson.id
        return
    if session.scalar(select(MoneyBack.id).where(MoneyBack.lesson_id == lesson.id)):
        raise fail("money_back_recorded")
    for entry in attendance.entries(session, lesson.id):
        right = right_for(session, lesson.id, entry.student_id)
        if right is None:
            continue
        if right.status != "open":
            raise fail("makeup_exists")
        session.delete(right)
        session.flush()
        if entry.mark == "excused":
            excused_right(session, lesson, entry)


def after_mark(session: Session, lesson: Lesson, entry: LessonStudent) -> None:
    if lesson.kind == "makeup":
        right = booked_on(session, lesson.id)
        if right:
            right.status = {"attended": "used", None: "booked"}.get(entry.mark, "ended")
        return
    if not missed(session, lesson) or not entry.place_id:
        return
    if entry.mark == "excused":
        excused_right(session, lesson, entry)
        return
    right = right_for(session, lesson.id, entry.student_id)
    if right and right.reason == "excused":
        if right.status != "open":
            raise fail("makeup_exists")
        session.delete(right)


def after_excuse(session: Session, lesson: Lesson, entry: LessonStudent) -> None:
    if lesson.kind == "makeup":
        right = booked_on(session, lesson.id)
        if right:  # a booked make-up that is excused, early or late, is the last one
            right.status = "ended"
    elif entry.mark == "excused" and missed(session, lesson) and entry.place_id:
        excused_right(session, lesson, entry)


attendance.AFTER_CANCEL.append(after_cancel)
attendance.AFTER_RESTORE.append(after_restore)
attendance.AFTER_MARK.append(after_mark)
attendance.AFTER_EXCUSE.append(after_excuse)


class TimeIn(BaseModel):
    course_id: str
    room_id: str
    date: Day
    start: TimeOfDay
    minutes: int
    teacher_id: str | None = None  # the office names the teacher


@router.post("/makeup-times", status_code=201)
def offer_time(
    body: TimeIn,
    principal: Principal = Depends(teaching),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    teacher_id = principal.id if principal.role == "teacher" else body.teacher_id or ""
    found(session, Teacher, teacher_id)
    course = found(session, Course, body.course_id)
    if course.kind != "individual":
        raise fail("no_group_makeups")
    if body.minutes not in (30, 45, 60):
        raise fail("unknown_length")
    if moment(body.date, body.start) <= clock.now():
        raise fail("in_the_past")
    term = joining.term_of(session, body.date)
    room = found(session, Room, body.room_id)
    timetable.check_room(session, course, teacher_id, room)
    timetable.check_hours(
        session, teacher_id, room, body.date.weekday(), body.start, body.minutes,
        teacher_hours=False,
    )
    timetable.check_clashes(
        session, [body.date], body.start, body.minutes, teacher_id, room.id
    )
    lesson = Lesson(
        term_id=term.id, course_id=course.id, teacher_id=teacher_id, room_id=room.id,
        date=body.date, start=body.start, minutes=body.minutes, kind="makeup",
    )
    session.add(lesson)
    session.commit()
    return lessons_out(session, [lesson])[0]


@router.get("/makeup-times")
def free_times(
    principal: Principal = Depends(teaching), session: Session = Depends(get_session)
) -> list[dict[str, Any]]:
    query = select(Lesson).where(
        Lesson.kind == "makeup", Lesson.date >= clock.today(), Lesson.status == "planned",
        Lesson.id.not_in(select(LessonStudent.lesson_id)),
    )
    if principal.role == "teacher":
        query = query.where(Lesson.teacher_id == principal.id)
    return lessons_out(session, session.scalars(query))


@router.delete("/makeup-times/{lesson_id}", status_code=204)
def remove_time(
    lesson_id: str,
    principal: Principal = Depends(teaching),
    session: Session = Depends(get_session),
) -> None:
    lesson = attendance.own_lesson(session, principal, lesson_id)
    if lesson.kind != "makeup" or attendance.entries(session, lesson.id):
        raise fail("wrong_state")
    session.delete(lesson)
    session.commit()


def bookable(session: Session, right: Right) -> list[Lesson]:
    """Free times of the child's own teacher, at least 24 hours ahead, in the same term."""
    query = select(Lesson).where(
        Lesson.kind == "makeup", Lesson.status == "planned",
        Lesson.teacher_id == right.teacher_id, Lesson.course_id == right.course_id,
        Lesson.term_id == right.term_id, Lesson.minutes == right.minutes,
        Lesson.date >= clock.today(), Lesson.id.not_in(select(LessonStudent.lesson_id)),
    )
    earliest = clock.now() + attendance.EXCUSE_NOTICE
    return [x for x in session.scalars(query) if moment(x.date, x.start) >= earliest]


@router.get("/my/makeups")
def my_makeups(
    principal: Principal = Depends(parent_only), session: Session = Depends(get_session)
) -> dict[str, Any]:
    family = families.own_family(session, principal)
    result = []
    for student in families.students_of(session, family.id):
        query = select(Right).where(Right.student_id == student.id, Right.status == "open")
        for right in session.scalars(query):
            course = found(session, Course, right.course_id)
            result.append(
                {
                    "id": right.id,
                    "student": student_name(student),
                    "course_cs": course.name_cs,
                    "course_en": course.name_en,
                    "missed": str(found(session, Lesson, right.origin_lesson_id).date),
                    "times": lessons_out(session, bookable(session, right), set()),
                }
            )
    return {"blocked": family.blocked, "rights": result}


class Book(BaseModel):
    lesson_id: str


@router.post("/my/makeups/{right_id}/book")
def book(
    right_id: str,
    body: Book,
    principal: Principal = Depends(parent_only),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    right = found(session, Right, right_id)
    student = families.own_student(session, principal, right.student_id)
    if found(session, Family, student.family_id).blocked:
        raise fail("blocked_unpaid")
    if right.status != "open":
        raise fail("wrong_state")
    lesson = found(session, Lesson, body.lesson_id)
    if lesson.id not in {x.id for x in bookable(session, right)}:
        raise fail("time_not_available")
    timetable.check_clashes(
        session, [lesson.date], lesson.start, lesson.minutes, None, None, [student.id],
        ignore=[lesson.id],
    )
    try:
        right.status, right.makeup_lesson_id = "booked", lesson.id
        session.flush()  # the unique column lets only one of two bookings through
        session.add(
            LessonStudent(lesson_id=lesson.id, student_id=student.id, place_id=right.place_id)
        )
        notify.family(
            session, student.family_id, "makeup",
            {
                "student": student_name(student),
                "date": str(lesson.date),
                "time": f"{lesson.start // 60:02d}:{lesson.start % 60:02d}",
                "teacher": found(session, Teacher, lesson.teacher_id).name,
            },
        )
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise fail("time_not_available") from error
    return lessons_out(session, [lesson], {student.id})[0]


def record(
    session: Session, student_id: str, place_id: str, lesson_id: str, term_id: str
) -> None:
    exists = session.scalar(
        select(MoneyBack.id).where(
            MoneyBack.lesson_id == lesson_id, MoneyBack.student_id == student_id
        )
    )
    if exists:
        return
    family_id = session.get_one(Student, student_id).family_id
    item = MoneyBack(
        family_id=family_id, student_id=student_id, place_id=place_id, lesson_id=lesson_id,
        term_id=term_id, recorded_on=clock.today(),
    )
    session.add(item)
    session.flush()
    publish(
        session, "moneyback.owed",
        {
            "id": item.id, "family_id": family_id, "student_id": student_id,
            "place_id": place_id, "lesson_id": lesson_id, "term_id": term_id,
            "lesson_date": str(session.get_one(Lesson, lesson_id).date),
        },
    )


def money_back_at_term_end(session: Session) -> None:
    """Daily. Runs again safely: each lesson and student is recorded once."""
    ended = [t.id for t in session.scalars(select(Term).where(Term.end < clock.today()))]
    rights = session.scalars(
        select(Right).where(
            Right.term_id.in_(ended), Right.reason.in_(["teacher", "school"]),
            Right.status == "open",
        )
    ).all()
    for right in rights:
        record(session, right.student_id, right.place_id, right.origin_lesson_id, right.term_id)
        right.status = "paid"
    # Group lessons that were cancelled and never moved.
    moved = select(Lesson.moved_from_id).where(
        Lesson.moved_from_id.is_not(None), Lesson.kind == "regular"
    )
    lost = session.scalars(
        select(Lesson)
        .join(Course, Course.id == Lesson.course_id)
        .where(
            Lesson.term_id.in_(ended), Course.kind == "group", Lesson.kind == "regular",
            Lesson.status != "planned", Lesson.id.not_in(moved),
        )
    ).all()
    for lesson in lost:
        for entry in attendance.entries(session, lesson.id):
            if entry.place_id and session.get_one(Place, entry.place_id).status != "held":
                record(session, entry.student_id, entry.place_id, lesson.id, lesson.term_id)
