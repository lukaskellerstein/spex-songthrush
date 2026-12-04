from typing import Any

from sqlalchemy.orm import Session

from messages.models import Family


def family_saved(session: Session, p: dict[str, Any]) -> None:
    family = session.get(Family, p["id"]) or Family(id=p["id"])
    family.name, family.language, family.parents = p["name"], p["language"], p["parents"]
    session.add(family)
