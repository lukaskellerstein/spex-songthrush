"""What the school says about summer places, and the question it asks before deciding."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.adapters.card import CardProvider
from app.db.models import SummerPayment
from app.domain import summer
from common import clock
from common.db import Database
from common.events import Event


def _payment(session: Session, ident: str) -> SummerPayment:
    payment = session.get(SummerPayment, uuid.UUID(ident))
    if payment is None:
        raise LookupError("payment not known")  # delivered again later
    return payment


def refund_due(session: Session, event: Event) -> None:
    data = event.data
    summer.request_refund(
        session, _payment(session, data["payment_id"]), data["reason"], data["by"]
    )


def booked(session: Session, event: Event) -> None:
    payment = _payment(session, event.data["payment_id"])
    payment.confirmed_at = payment.confirmed_at or clock.now()


def paid_before_replier(db: Database, cards: CardProvider):
    def summer_paid_before(data: dict[str, Any]) -> dict[str, Any]:
        with db.transaction() as session:
            payments = summer.paid_before(
                session,
                cards,
                uuid.UUID(data["course_id"]),
                datetime.fromisoformat(data["at"]),
            )
        return {"payments": payments}

    return summer_paid_before
