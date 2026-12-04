"""Small helpers every API uses."""

import uuid
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session


def new_id() -> str:
    return str(uuid.uuid4())


def fail(code: str, status: int = 422) -> HTTPException:
    return HTTPException(status, code)


def found[T](session: Session, model: type[T], key: Any) -> T:
    row = session.get(model, key)
    if row is None:
        raise fail("not_found", 404)
    return row


def row(item: Any) -> dict[str, Any]:
    """A database row as the API returns it."""
    return {c.name: getattr(item, c.name) for c in item.__table__.columns}
