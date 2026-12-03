"""This service's own tables (AD-1), beyond the shared outbox and inbox."""

import uuid

from sqlalchemy.orm import Mapped, mapped_column

from songthrush_common.db import Base


class Contact(Base):
    """Projection of `school.family_changed`: the parent a family's messages go to."""

    __tablename__ = "contacts"

    family_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    email: Mapped[str]
    name: Mapped[str]  # the parent's
    language: Mapped[str]  # cs | en
    version: Mapped[int]  # of school.family_changed
