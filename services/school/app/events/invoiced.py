"""An invoiced enrolment's lessons are cancelled, not removed, when the calendar changes (R8)."""

import uuid

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.db.models import Enrolment
from common.events import Event


def invoice_issued(session: Session, event: Event) -> None:
    ids = [uuid.UUID(i) for i in event.data["enrolment_ids"]]
    session.execute(update(Enrolment).where(Enrolment.id.in_(ids)).values(invoiced=True))
