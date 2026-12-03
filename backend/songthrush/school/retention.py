"""Delete a family's data one year after it left, and an applicant's who never joined one
year after their last application. School deletes its own and tells the other services."""

from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from songthrush.common import clock, events
from songthrush.common.fields import FAMILY_DELETED
from songthrush.school import planning
from songthrush.school.models import (
    Application,
    BillingTold,
    ConcertItem,
    ConfirmationAnswer,
    Debt,
    Family,
    LessonStudent,
    MoneyBack,
    PastTrial,
    Place,
    Rental,
    Student,
)

YEAR = timedelta(days=365)


def _joined(db: Session, family: Family, ids: list[int], wishes: list[Application]) -> bool:
    accepted = any(a.status == "accepted" for a in wishes)
    if accepted or db.get(BillingTold, family.id) is not None:
        return True
    return any(
        db.scalar(select(model.id).where(model.student_id.in_(ids)).limit(1)) is not None
        for model in (Place, LessonStudent, Rental)
    )


def _due(db: Session, family: Family) -> bool:
    ids = list(db.scalars(select(Student.id).where(Student.family_id == family.id)))
    wishes = list(db.scalars(select(Application).where(Application.student_id.in_(ids))))
    year_ago = planning.today() - YEAR
    # Someone who applied again within the year is not gone.
    fresh = [
        a for a in wishes if a.status in planning.OPEN and planning.day_of(a.created_at) > year_ago
    ]
    if fresh:
        return False
    if family.left_on is not None and family.left_on <= year_ago:
        return True
    return bool(wishes) and not _joined(db, family, ids, wishes)


def delete_family(db: Session, family: Family) -> None:
    ids = list(db.scalars(select(Student.id).where(Student.family_id == family.id)))
    # A trial lesson that took place stays counted for the teacher, with no name on it.
    for wish in db.scalars(select(Application).where(Application.student_id.in_(ids))):
        if wish.trial_date and planning.moment(wish.trial_date, wish.trial_end) <= clock.now():
            db.add(
                PastTrial(
                    teacher_id=wish.trial_teacher_id,
                    date=wish.trial_date,
                    start=wish.trial_start,
                    end=wish.trial_end,
                )
            )
    db.flush()
    # In this order: each of these points at a student or the family.
    for model in (
        MoneyBack,
        ConcertItem,
        ConfirmationAnswer,
        LessonStudent,
        Place,
        Rental,
        Application,
    ):
        db.execute(delete(model).where(model.student_id.in_(ids)))
    db.execute(delete(BillingTold).where(BillingTold.family_id == family.id))
    db.execute(delete(Debt).where(Debt.family_id == family.id))
    db.execute(delete(Student).where(Student.family_id == family.id))
    events.publish(db, FAMILY_DELETED, {"family_id": family.id, "account_id": family.account_id})
    db.delete(family)
    db.flush()


def purge(db: Session) -> None:
    """The job."""
    for family in list(db.scalars(select(Family).order_by(Family.id))):
        if _due(db, family):
            delete_family(db, family)
