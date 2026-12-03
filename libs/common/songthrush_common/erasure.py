"""What every service needs to forget a family: the tombstone, its lock, and rows as
plain data for the export (no domain rules).

A service that gets `school.family_erased` marks the family here; every handler or job
that writes family data asks `erased` first, so a late or replayed event brings nothing
back. Both take the family's advisory lock, so an erasure and a concurrent writer take
turns. Lock several families in the order of their ids.
"""

import uuid
from collections.abc import Collection, Iterable
from datetime import datetime

from pydantic_core import to_jsonable_python
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Mapped, Session, mapped_column

from . import clock
from .db import Base, advisory_xact_lock


class ErasedFamily(Base):
    __tablename__ = "erased_families"

    family_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    erased_at: Mapped[datetime]


def _id(family_id: uuid.UUID | str) -> uuid.UUID:
    return uuid.UUID(str(family_id))


def lock(session: Session, family_id: uuid.UUID | str) -> None:
    advisory_xact_lock(session, f"erasure:{_id(family_id)}")


def erased(session: Session, family_id: uuid.UUID | str) -> bool:
    lock(session, family_id)
    return session.get(ErasedFamily, _id(family_id)) is not None


def mark_erased(session: Session, family_id: uuid.UUID | str) -> None:
    """Once; again changes nothing."""
    lock(session, family_id)
    session.execute(
        insert(ErasedFamily)
        .values(family_id=_id(family_id), erased_at=clock.now())
        .on_conflict_do_nothing(index_elements=[ErasedFamily.family_id])
    )


def record(row, without: Collection[str] = ()) -> dict:
    """A table row as JSON values, column by column, leaving out `without`."""
    return to_jsonable_python(
        {
            column.name: getattr(row, column.name)
            for column in row.__table__.columns
            if column.name not in without
        }
    )


def records(rows: Iterable, without: Collection[str] = ()) -> list[dict]:
    return [record(row, without) for row in rows]
