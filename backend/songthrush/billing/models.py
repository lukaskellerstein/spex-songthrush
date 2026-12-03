from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from songthrush.common.db import Base


class Price(Base):
    """The price of one term, in whole CZK."""

    __tablename__ = "prices"

    # The school year by the calendar year in which it starts: 2026 is 2026/27.
    year: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    item: Mapped[str] = mapped_column(String(40), primary_key=True)
    czk: Mapped[int] = mapped_column(Integer)
