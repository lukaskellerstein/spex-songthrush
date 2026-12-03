"""What identity keeps about a family (request songthrush.identity.export_family)."""

import uuid
from typing import Any

from sqlalchemy import select

from app.db.models import Account
from common.db import Database


def exporter(db: Database):
    def export_family(data: dict[str, Any]) -> dict[str, Any]:
        query = select(Account).where(Account.family_id == uuid.UUID(data["family_id"]))
        with db.transaction() as session:
            return {
                "accounts": [
                    {"email": a.email, "name": a.name, "language": a.language}
                    for a in session.scalars(query)
                ]
            }

    return export_family
