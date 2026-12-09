"""Learns of payments whose parent never came back, and sends refunds."""

import logging

from sqlalchemy import select

from app.adapters.card import CardProvider
from app.db.models import SummerPayment, SummerRefund
from app.domain import summer
from common.db import Database

log = logging.getLogger("songthrush.billing")


def run(db: Database, cards: CardProvider) -> None:
    """One transaction each, so that one that fails does not hold back the others."""
    with db.transaction() as session:
        started = list(
            session.scalars(select(SummerPayment.id).where(SummerPayment.state == "started"))
        )
        due = list(session.scalars(select(SummerRefund.id).where(SummerRefund.state == "due")))
    for ident in started:
        with db.transaction() as session:
            payment = session.get(SummerPayment, ident)
            if payment:
                summer.refresh(session, cards, payment, summer.SYSTEM)
    for ident in due:
        try:
            with db.transaction() as session:
                summer.run_refund(session, cards, ident)
        except Exception as error:
            # Unknown whether it went: it stays due and is asked again with the same key.
            log.error("refund %s failed: %s", ident, type(error).__name__)
