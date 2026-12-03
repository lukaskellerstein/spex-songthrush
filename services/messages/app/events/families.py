"""Parents' addresses and language, copied from the school."""

import uuid

from sqlalchemy.orm import Session

from app.db.models import ContactCopy
from common.events import Event


def family_changed(session: Session, event: Event) -> None:
    data = event.data
    session.merge(
        ContactCopy(
            family_id=uuid.UUID(data["family_id"]),
            language=data["language"],
            contacts=data["contacts"],
        )
    )
