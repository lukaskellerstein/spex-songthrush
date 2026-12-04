"""Lessons and places as the API shows them."""

from collections.abc import Iterable
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from school import times
from school.models import (
    Building,
    Course,
    Lesson,
    LessonStudent,
    Room,
    Student,
    Teacher,
)


def student_name(student: Student) -> str:
    return f"{student.first_name} {student.last_name}"


def lessons_out(
    session: Session, lessons: Iterable[Lesson], only_students: set[str] | None = None
) -> list[dict[str, Any]]:
    """only_students: show no other student's name, mark or note (for parents)."""
    result = []
    for lesson in sorted(lessons, key=lambda x: (x.date, x.start)):
        room = session.get_one(Room, lesson.room_id)
        course = session.get_one(Course, lesson.course_id)
        entries = session.execute(
            select(LessonStudent, Student)
            .join(Student, Student.id == LessonStudent.student_id)
            .where(LessonStudent.lesson_id == lesson.id)
            .order_by(Student.last_name, Student.first_name)
        ).all()
        result.append(
            {
                "id": lesson.id,
                "date": str(lesson.date),
                "start": times.text(lesson.start),
                "end": times.text(lesson.start + lesson.minutes),
                "minutes": lesson.minutes,
                "kind": lesson.kind,
                "status": lesson.status,
                "course_cs": course.name_cs,
                "course_en": course.name_en,
                "course_kind": course.kind,
                "teacher_id": lesson.teacher_id,
                "teacher": session.get_one(Teacher, lesson.teacher_id).name,
                "room_id": room.id,
                "room": room.name,
                "building": session.get_one(Building, room.building_id).name,
                "students": [
                    {
                        "student_id": student.id,
                        "name": student_name(student),
                        "mark": entry.mark,
                        "note": entry.note,
                        "excused_at": entry.excused_at.isoformat() if entry.excused_at else None,
                    }
                    for entry, student in entries
                    if only_students is None or student.id in only_students
                ],
            }
        )
    return result
