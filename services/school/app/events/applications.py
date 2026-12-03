import uuid

from sqlalchemy.orm import Session

from app.db import applications
from common.events import Event


def email_confirmed(session: Session, event: Event) -> None:
    applications.confirm(session, uuid.UUID(event.data["application_id"]))
