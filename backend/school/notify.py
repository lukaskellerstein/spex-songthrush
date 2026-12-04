"""Ask the messages service to tell a family something. It knows the addresses and choices."""

from typing import Any

from sqlalchemy.orm import Session

from common.events import publish


def family(session: Session, family_id: str, kind: str, params: dict[str, Any]) -> None:
    publish(session, "notify", {"family_id": family_id, "kind": kind, "params": params})
