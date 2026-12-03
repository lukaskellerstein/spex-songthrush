"""Parent accounts follow the family's contacts; teacher accounts follow the teacher."""

import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import Account
from common.events import Event


def family_changed(session: Session, event: Event) -> None:
    data = event.data
    family_id = uuid.UUID(data["family_id"])
    wanted = {c["email"]: c for c in data["contacts"]}
    existing = session.scalars(select(Account).where(Account.family_id == family_id)).all()
    for account in existing:
        if account.email not in wanted:
            session.delete(account)
    session.flush()
    for email, contact in wanted.items():
        found = session.scalar(
            select(Account).where(Account.kind == "parent", Account.email == email)
        )
        if found is None:
            session.add(
                Account(
                    kind="parent",
                    role="parent",
                    email=email,
                    name=contact["name"],
                    language=data["language"],
                    family_id=family_id,
                )
            )
        else:
            found.family_id, found.name = family_id, contact["name"]
            found.language = data["language"]


def teacher_changed(session: Session, event: Event) -> None:
    data = event.data
    query = select(Account).where(Account.teacher_id == uuid.UUID(data["teacher_id"]))
    for account in session.scalars(query):
        account.name = data["name"]


def family_erased(session: Session, event: Event) -> None:
    session.execute(delete(Account).where(Account.family_id == uuid.UUID(event.data["family_id"])))
