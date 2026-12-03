"""Events identity listens to."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush_common import erasure
from songthrush_common.consumer import Subscription
from songthrush_common.events import Envelope

from . import privacy, rules, service
from .models import Account


def family_changed(session: Session, envelope: Envelope) -> None:
    """`school.family_changed` creates or updates the family's parent account.

    The account stays active when the family has left: invoices stay reachable.
    A newer version wins; older and repeated ones are ignored, as is every one for a
    family that has been erased.
    """
    data = envelope.data
    family_id = uuid.UUID(data["family_id"])
    if erasure.erased(session, family_id):
        return
    version = int(data["version"])
    email = rules.normalise_email(data["email"])
    name = data.get("parent_name") or data["name"]
    language = data.get("language") if data.get("language") in rules.LANGUAGES else "cs"

    account = session.scalar(
        select(Account)
        .where(Account.family_id == family_id, Account.role == "parent")
        .with_for_update()
    )
    if account is None:
        account = Account(
            email=email,
            name=name,
            role="parent",
            family_id=family_id,
            language=language,
            family_version=version,
            active=True,
            version=0,
        )
        session.add(account)
        service.announce(session, account)
        return
    if not rules.is_newer(version, account.family_version):
        return
    email_changed = account.email != email
    changed = email_changed or account.name != name
    account.email, account.name, account.language = email, name, language
    account.family_version = version
    if email_changed:
        service.end_sessions(session, account.id)
        service.end_unused_links(session, account.id)
    if changed:
        service.announce(session, account)


def family_erased(session: Session, envelope: Envelope) -> None:
    privacy.erase(session, uuid.UUID(envelope.data["family_id"]))


SUBSCRIPTIONS = [
    Subscription("school.family_changed", family_changed),
    Subscription("school.family_erased", family_erased),
]
