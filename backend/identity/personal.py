"""Parent accounts: the download, and deleting them with their sessions and links."""

from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from identity.models import Account, LoginLink, LoginSession


def account_data(session: Session, account_id: str) -> dict[str, Any]:
    mine = session.get_one(Account, account_id)
    query = select(Account).where(Account.family_id == mine.family_id).order_by(Account.email)
    return {
        "accounts": [
            {"email": a.email, "name": a.name, "language": a.language, "active": a.active}
            for a in session.scalars(query)
        ]
    }


def family_deleted(session: Session, p: dict[str, Any]) -> None:
    query = select(Account.id).where(Account.role == "parent", Account.id.in_(p["parent_ids"]))
    ids = list(session.scalars(query))
    ids += list(session.scalars(select(Account.id).where(Account.family_id == p["id"])))
    for model in (LoginLink, LoginSession):
        session.execute(delete(model).where(model.account_id.in_(ids)))
    session.execute(delete(Account).where(Account.id.in_(ids)))
