from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Account


def family_upserted(db: Session, data: dict, event_id: str) -> None:
    account = db.scalar(select(Account).where(Account.family_id == data["family_id"]))
    if not account:
        account = Account(family_id=data["family_id"], is_parent=True, role="parent", email=data["email"])
        db.add(account)
    account.email, account.name, account.language = data["email"], data["name"], data["language"]


def family_deleted(db: Session, data: dict, event_id: str) -> None:
    account = db.scalar(select(Account).where(Account.family_id == data["family_id"]))
    if account:
        db.delete(account)


HANDLERS = {"school.family.upserted": family_upserted, "school.family.deleted": family_deleted}
