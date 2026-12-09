"""What billing says about summer payments, and the questions others ask the school."""

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.db import summer
from common.db import Database
from common.events import Event


def paid(session: Session, event: Event) -> None:
    summer.apply_payment(session, event.data)


def payment_failed(session: Session, event: Event) -> None:
    summer.payment_failed(session, uuid.UUID(event.data["booking_id"]))


def refunded(session: Session, event: Event) -> None:
    summer.refunded(session, event.data)


def hold_replier(db: Database):
    def summer_hold(data: dict[str, Any]) -> dict[str, Any]:
        with db.transaction() as session:
            return summer.hold_for_payment(
                session, uuid.UUID(data["booking_id"]), uuid.UUID(data["family_id"])
            )

    return summer_hold


def signup_replier(db: Database):
    def confirm_signup(data: dict[str, Any]) -> dict[str, Any]:
        with db.transaction() as session:
            return summer.confirm_signup(session, uuid.UUID(data["signup_id"]))

    return confirm_signup
