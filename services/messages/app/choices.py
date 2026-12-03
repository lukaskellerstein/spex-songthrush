"""A family's switched-off messages, as stored."""

import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from songthrush_common.db import advisory_xact_lock

from .models import SwitchedOff


def switched_off(session: Session, family_id: uuid.UUID) -> set[tuple[str, str]]:
    rows = session.execute(
        select(SwitchedOff.channel, SwitchedOff.category).where(SwitchedOff.family_id == family_id)
    )
    return {(channel, category) for channel, category in rows}


def families_without(session: Session, channel: str, category: str) -> set[uuid.UUID]:
    """The families that switched this one off."""
    return set(
        session.scalars(
            select(SwitchedOff.family_id).where(
                SwitchedOff.channel == channel, SwitchedOff.category == category
            )
        )
    )


def replace(session: Session, family_id: uuid.UUID, off: set[tuple[str, str]]) -> None:
    advisory_xact_lock(session, f"messages:choices:{family_id}")
    session.execute(delete(SwitchedOff).where(SwitchedOff.family_id == family_id))
    session.add_all(
        SwitchedOff(family_id=family_id, channel=channel, category=category)
        for channel, category in sorted(off)
    )
