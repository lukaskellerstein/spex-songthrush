"""Parent accounts follow the school's families."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from common.events import Handler
from identity.accounts import announce, normal_email, send_link, set_active
from identity.models import Account
from identity.personal import family_deleted


def family_saved(session: Session, p: dict[str, Any]) -> None:
    wanted = {parent["id"] for parent in p["parents"]}
    for old in session.scalars(select(Account).where(Account.family_id == p["id"])).all():
        if old.id not in wanted and old.active:
            set_active(session, old, False)
    session.flush()
    for parent in p["parents"]:
        email = normal_email(parent["email"])
        account: Account | None = session.get(Account, parent["id"])
        other = session.scalar(select(Account).where(Account.email == email))
        if other and (account is None or other.id != account.id):
            if other.role != "parent" or other.active:
                continue  # The address is a staff account's; staff and parents stay apart.
            session.delete(other)
            session.flush()
        if account is None:
            account = Account(id=parent["id"], role="parent", email=email, name=parent["name"])
            session.add(account)
        account.email, account.name = email, parent["name"]
        account.language, account.family_id, account.active = p["language"], p["id"], True
        session.flush()
        announce(session, account, "account.changed")


def handlers(public_url: str) -> dict[str, Handler]:
    def parent_invite(session: Session, p: dict[str, Any]) -> None:
        send_link(session, p["email"], public_url)

    return {
        "family.saved": family_saved,
        "parent.invite": parent_invite,
        "family.deleted": family_deleted,
    }
