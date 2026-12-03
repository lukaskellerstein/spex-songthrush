"""Invoice numbers with no gaps in each calendar year, for example 2026-0001.

The number is taken in the same transaction that saves the invoice: the counter's row is
locked until then, and a rollback gives the number back.
"""

from sqlalchemy import text
from sqlalchemy.orm import Session

_ENSURE = text(
    "insert into invoice_numbers (year, next) values (:year, 1) on conflict (year) do nothing"
)


def take(db: Session, year: int) -> str:
    db.execute(_ENSURE, {"year": year})
    after = db.execute(
        text("update invoice_numbers set next = next + 1 where year = :year returning next"),
        {"year": year},
    ).scalar_one()
    return f"{year}-{after - 1:04d}"


def peek(db: Session, year: int) -> int:
    """The number that the next invoice of the year gets."""
    found = db.execute(
        text("select next from invoice_numbers where year = :year"), {"year": year}
    ).scalar()
    return found or 1


def set_first(db: Session, year: int, first: int) -> None:
    db.execute(_ENSURE, {"year": year})
    db.execute(
        text("update invoice_numbers set next = :first where year = :year"),
        {"year": year, "first": first},
    )
