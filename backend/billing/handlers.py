from typing import Any

from sqlalchemy.orm import Session

from billing.models import Family
from common.events import Handler


def family_saved(session: Session, p: dict[str, Any]) -> None:
    family = session.get(Family, p["id"]) or Family(id=p["id"])
    family.name, family.language = p["name"], p["language"]
    family.parents, family.students = p["parents"], p["students"]
    session.add(family)


HANDLERS: dict[str, Handler] = {"family.saved": family_saved}
