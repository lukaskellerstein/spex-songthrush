from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from st_common import events
from st_common.errors import AppError

from .models import Account, LoginLink
from .passwords import hash_password


def normalise(email: str) -> str:
    email = email.strip().lower()
    local, _, domain = email.partition("@")
    if not local or "." not in domain or any(c.isspace() or c in ",;<>" for c in email):
        raise AppError("bad_email", 422)
    return email


def announce(db: Session, account: Account) -> None:
    if not account.is_parent:
        events.publish(db, "identity.account.upserted", {
            "id": account.id, "role": account.role, "name": account.name,
            "email": account.email, "active": account.active,
        })


def create_staff(db: Session, email: str, name: str, role: str, password: str, id: str | None = None) -> Account:
    email = normalise(email)
    if db.scalar(select(Account).where(Account.email == email, Account.is_parent.is_(False))):
        raise AppError("email_taken")
    account = Account(email=email, name=name.strip(), role=role, is_parent=False,
                      password_hash=hash_password(password))
    if id:
        account.id = id
    db.add(account)
    db.flush()
    announce(db, account)
    return account


def set_active(db: Session, account: Account, active: bool) -> None:
    account.active = active
    if not active:
        db.execute(delete(LoginLink).where(LoginLink.account_id == account.id))
    events.publish(db, "identity.account.status", {"id": account.id, "active": active})
    announce(db, account)
