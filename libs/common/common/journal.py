"""What must survive a restore, written beside the backups and not in a database (R11).

One JSON file per record. A record holds whole table rows, so that a restore can put them
back. Writing the same record again replaces it."""

import json
import uuid
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any


def row(item: Any) -> dict[str, Any]:
    """One row of a mapped object, ready for JSON."""
    return {c.name: getattr(item, c.name) for c in item.__table__.columns}


def values(model: type, stored: dict[str, Any]) -> dict[str, Any]:
    """Turns a stored row back into the column types of the model."""
    readers: dict[type, Any] = {
        uuid.UUID: uuid.UUID,
        datetime: datetime.fromisoformat,
        date: date.fromisoformat,
        time: time.fromisoformat,
        Decimal: Decimal,
    }
    found = {}
    for column in model.__table__.columns:  # type: ignore[attr-defined]
        value = stored.get(column.name)
        try:
            reader = readers.get(column.type.python_type)
        except NotImplementedError:
            reader = None
        found[column.name] = reader(value) if reader and value is not None else value
    return found


def write(directory: str, kind: str, key: object, record: dict[str, Any]) -> None:
    folder = Path(directory) / kind
    folder.mkdir(parents=True, exist_ok=True)
    temporary = folder / f".{key}.tmp"
    temporary.write_text(json.dumps(record, default=str, ensure_ascii=False))
    temporary.replace(folder / f"{key}.json")


def read(directory: str, kind: str) -> list[dict[str, Any]]:
    """All records of a kind, oldest first."""
    folder = Path(directory) / kind
    files = sorted(folder.glob("*.json"), key=lambda p: (p.stat().st_mtime_ns, p.name))
    return [json.loads(p.read_text()) for p in files]
