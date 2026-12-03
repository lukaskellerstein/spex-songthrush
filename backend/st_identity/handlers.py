import uuid

from sqlalchemy import delete, select

from .models import Account, Token


def family_saved(s, p):
    a = s.scalar(select(Account).where(Account.family_id == p["id"]))
    email = p["email"].strip().lower()
    if a is None:
        a = Account(id=str(uuid.uuid4()), role="parent", is_parent=True, family_id=p["id"], email=email, name=p["name"])
        s.add(a)
    elif a.email != email:
        s.execute(delete(Token).where(Token.account_id == a.id))  # old address loses access
    a.email, a.name, a.language = email, p["name"], p["language"]


def family_erased(s, p):
    s.execute(delete(Account).where(Account.family_id == p["id"]))


HANDLERS = {"family.saved": family_saved, "family.erased": family_erased}
