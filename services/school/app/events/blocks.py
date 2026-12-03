import uuid

from sqlalchemy.orm import Session

from app.db.models import FamilyBlock
from common.events import Event


def family_block_changed(session: Session, event: Event) -> None:
    data = event.data
    session.merge(FamilyBlock(family_id=uuid.UUID(data["family_id"]), blocked=data["blocked"]))
