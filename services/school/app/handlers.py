"""Events this service listens to."""

import uuid

from sqlalchemy.orm import Session

from songthrush_common.consumer import Subscription
from songthrush_common.events import Envelope

from .models import Family, FamilyBlock, Teacher


def account_changed(session: Session, envelope: Envelope) -> None:
    """`identity.account_changed` of a teacher creates or updates the teacher's profile.

    A newer version wins; older and repeated ones are ignored, as are other roles. The
    event carries the whole state; instruments and availability are school's own and stay.
    """
    data = envelope.data
    if data["role"] != "teacher":
        return
    teacher_id = uuid.UUID(data["account_id"])
    version = int(data["version"])
    teacher = session.get(Teacher, teacher_id, with_for_update=True)
    if teacher is None:
        teacher = Teacher(id=teacher_id, instruments=[])
        session.add(teacher)
    elif version <= teacher.version:
        return
    teacher.name = data["name"]
    teacher.email = data["email"]
    teacher.active = bool(data["active"])
    teacher.version = version


def family_block_changed(session: Session, envelope: Envelope) -> None:
    """`billing.family_block_changed`: whether the family may book make-ups. Newer wins."""
    data = envelope.data
    family_id = uuid.UUID(data["family_id"])
    version = int(data["version"])
    # The row lock makes this and an erasure of the family take turns.
    family = session.get(Family, family_id, with_for_update=True)
    if family is not None and family.erased_at is not None:
        return
    block = session.get(FamilyBlock, family_id, with_for_update=True)
    if block is None:
        block = FamilyBlock(family_id=family_id)
        session.add(block)
    elif version <= block.version:
        return
    block.blocked = bool(data["blocked"])
    block.version = version


SUBSCRIPTIONS = [
    Subscription("identity.account_changed", account_changed),
    Subscription("billing.family_block_changed", family_block_changed),
]
