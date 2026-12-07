"""Billing says which families are blocked; here is what the school refuses them."""

import uuid

from sqlalchemy.orm import Session

from app.db.models import FamilyBlock, Term
from app.domain.holds import no_new_place
from common import clock
from common.web import conflict


def is_blocked(session: Session, family_id: uuid.UUID) -> bool:
    block = session.get(FamilyBlock, family_id)
    return bool(block and block.blocked)


def refuse(session: Session, family_id: uuid.UUID) -> None:
    if is_blocked(session, family_id):
        raise conflict("family_held_back")


def refuse_new_place(session: Session, family_id: uuid.UUID, term: Term) -> None:
    if no_new_place(is_blocked(session, family_id), term.first_day, clock.today()):
        raise conflict("family_held_back")
