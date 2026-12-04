from sqlalchemy import JSON, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Family(Base):
    """A copy of the school's family: who is billed."""

    __tablename__ = "families"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    language: Mapped[str] = mapped_column(String(2))
    parents: Mapped[list] = mapped_column(JSON)  # [{id, name, email, phone}]
    students: Mapped[list] = mapped_column(JSON)  # [{id, name}]
