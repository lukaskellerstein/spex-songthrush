"""Teachers mark, parents excuse (FR-020, FR-021)."""

import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.lessons import listing_of
from app.db import cancellations, makeup, timetable
from app.db.models import Excuse, Lesson, MakeupBooking, Participant, Student, shared
from app.domain import attendance
from common import clock
from common.api import Text, Tx, get_or_404
from common.auth import Identity, require
from common.web import ApiError, conflict, not_found

router = APIRouter()


class Mark(BaseModel):
    participant_id: uuid.UUID
    mark: Literal["attended", "excused", "not_excused", "cancelled_teacher"]
    note: Text = ""


class Marks(BaseModel):
    marks: list[Mark] = Field(min_length=1, max_length=500)


@router.put("/lessons/{ident}/marks")
def mark(
    ident: uuid.UUID,
    body: Marks,
    session: Tx,
    identity: Identity = Depends(require("teacher", "office")),
) -> dict[str, Any]:
    timetable.lock(session)
    lesson = get_or_404(session, Lesson, ident)
    if identity.role == "teacher" and str(lesson.teacher_id) != identity.teacher_id:
        raise not_found()
    if lesson.state == "moved" or lesson.state == "cancelled_school":
        raise conflict("lesson_not_planned")
    participants = {
        p.id: p
        for p in session.scalars(select(Participant).where(Participant.lesson_id == lesson.id))
    }
    # The teacher reporting before the lesson that they cannot hold it is a cancellation.
    cancelling = {m.mark for m in body.marks} == {"cancelled_teacher"} and {
        m.participant_id for m in body.marks
    } == set(participants)
    if lesson.starts_at > clock.now() and not cancelling:
        raise conflict("lesson_not_started")
    excuses = dict(
        session.execute(
            select(Excuse.participant_id, Excuse.in_time).where(
                Excuse.participant_id.in_(participants)
            )
        ).all()
    )
    before = {str(p.id): p.mark for p in participants.values()}
    if lesson.state == "planned" and cancelling:
        cancellations.cancel(session, [lesson], "teacher", identity.account_id)
    elif lesson.state == "cancelled_teacher" and not cancelling:
        # Marked as cancelled by mistake: the time must still be free.
        lesson.state = "planned"
    for item in body.marks:
        participant = participants.get(item.participant_id)
        if participant is None:
            raise not_found()
        if item.mark not in attendance.allowed_marks(excuses.get(participant.id)):
            raise conflict("excuse_fixes_mark")
        participant.mark, participant.note = item.mark, item.note
        participant.marked_by = uuid.UUID(identity.account_id)
        participant.active = lesson.state == "planned"
    makeup.follow_marks(session, lesson)
    session.flush()
    after = {str(p.id): p.mark for p in participants.values()}
    if before != after:
        shared.record(session, identity.account_id, "marks", lesson.id, before, after)
    return {"state": lesson.state, "marks": after}


@router.post("/participants/{ident}/excuse", status_code=201)
def excuse(
    ident: uuid.UUID,
    session: Tx,
    identity: Identity = Depends(require("parent", "office")),
) -> dict[str, Any]:
    participant = get_or_404(session, Participant, ident)
    student = session.get(Student, participant.student_id)
    assert student
    if identity.role == "parent" and str(student.family_id) != identity.family_id:
        raise not_found()
    now = clock.now()
    if participant.starts_at <= now:
        raise conflict("lesson_started")
    booking = session.scalar(
        select(MakeupBooking).where(
            MakeupBooking.lesson_id == participant.lesson_id, MakeupBooking.state == "booked"
        )
    )
    if booking:
        # Excusing from a make-up lesson is cancelling it.
        state = makeup.cancel_by_parent(session, booking)
        return {
            "in_time": state == "returned",
            "mark": None if state == "returned" else "not_excused",
        }
    if not participant.active or participant.mark:
        raise ApiError(409, "lesson_not_planned")
    if session.scalar(select(Excuse.id).where(Excuse.participant_id == participant.id)):
        raise conflict("already_excused")
    in_time = attendance.in_time(participant.starts_at, now)
    session.add(Excuse(participant_id=participant.id, received_at=now, in_time=in_time))
    participant.mark = "excused" if in_time else "not_excused"
    participant.marked_by = uuid.UUID(identity.account_id)
    shared.record(
        session,
        identity.account_id,
        "excuse",
        participant.id,
        {"mark": None},
        {"mark": participant.mark},
    )
    return {"in_time": in_time, "mark": participant.mark}


@router.get("/lessons/unmarked")
def unmarked(session: Tx, _: Identity = Depends(require("office"))) -> dict[str, Any]:
    """Past lessons still waiting for marks, and cancelled group lessons never moved (R16)."""
    now = clock.now()
    missing = (
        select(Participant.lesson_id)
        .join(Lesson, Lesson.id == Participant.lesson_id)
        .where(Lesson.state == "planned", Lesson.starts_at <= now, Participant.mark.is_(None))
    )
    cancelled = select(Lesson.id).where(
        Lesson.group_id.is_not(None),
        Lesson.state.in_(("cancelled_teacher", "cancelled_school")),
    )
    return {
        "unmarked": listing_of(session, Lesson.id.in_(missing)),
        "cancelled_group_lessons": listing_of(session, Lesson.id.in_(cancelled)),
    }
