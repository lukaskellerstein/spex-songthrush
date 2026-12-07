"""Card payments for the summer course: no sign-in, no invoice."""

import csv
import io
import logging
from datetime import date, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from billing import cards
from billing.models import PayBack, SummerPayment
from billing.payments import CardAnswer
from common import clock
from common.auth import require
from common.events import publish
from common.service import get_session
from common.web import fail, found

router = APIRouter()
office = require("director", "office")


def open_payment(session: Session, booking_id: str) -> SummerPayment:
    """A payment that can still be made: the place is held and nothing happened yet."""
    payment = found(session, SummerPayment, booking_id)
    held = session.scalar(select(SummerPayment.id).where(
        SummerPayment.id == payment.id, SummerPayment.held_until > clock.now()))
    if payment.status != "started":
        raise fail("wrong_state")
    if not held:
        raise fail("hold_expired")
    return payment


@router.post("/public/summer/{booking_id}/card", status_code=201)
def start(booking_id: str, session: Session = Depends(get_session)) -> dict[str, Any]:
    """404 for a moment after booking, until the school's event has arrived."""
    payment = open_payment(session, booking_id)
    return {"url": cards.provider.start(payment.id, payment.amount), "amount": payment.amount}


@router.post("/public/summer/{booking_id}/finish")
def finish(
    booking_id: str, body: CardAnswer, session: Session = Depends(get_session)
) -> dict[str, str]:
    payment = open_payment(session, booking_id)
    if cards.provider.succeeded(payment.id, body.answer):
        payment.status, payment.paid_on = "paid", clock.today()
        publish(session, "summer.paid",
                {"booking_id": payment.id, "paid_on": str(payment.paid_on)})
    else:
        payment.status = "failed"
        publish(session, "summer.failed", {"booking_id": payment.id})
    session.commit()
    return {"status": payment.status}


def held(session: Session, p: dict[str, Any]) -> None:
    if session.get(SummerPayment, p["booking_id"]) is None:
        session.add(SummerPayment(
            id=p["booking_id"], course_id=p["course_id"],
            course_start=date.fromisoformat(p["course_start"]), amount=p["amount"],
            parent_name=p["parent_name"], email=p["email"], child_name=p["child_name"],
            held_until=datetime.fromisoformat(p["held_until"]), status="started",
            created_at=clock.now(),
        ))


def joined(session: Session, p: dict[str, Any]) -> None:
    payment = session.get(SummerPayment, p["booking_id"])
    if payment:
        payment.family_id = p["family_id"]


def refund(session: Session, p: dict[str, Any]) -> None:
    """The whole amount back to the card, once. If that fails, the office sends it by bank."""
    payment = session.get(SummerPayment, p["booking_id"])
    if payment is None or payment.status != "paid":
        return
    try:
        done = cards.provider.refund(payment.id, payment.amount)
    except Exception:
        logging.getLogger("summer").exception("card refund failed")
        done = False
    if done:
        payment.status, payment.refunded_on = "refunded", clock.today()
        return
    item = PayBack(
        family_id=payment.family_id or "", family_name=payment.parent_name,
        amount=payment.amount, created_on=clock.today(), invoice_id=None,
        reason=f"Letní kurz od {payment.course_start:%d.%m.%Y}, {payment.child_name}: "
        "vrácení na kartu se nezdařilo",
    )
    session.add(item)
    session.flush()
    payment.status, payment.pay_back_id = "refund_due", item.id


def forget_unpaid(session: Session) -> None:
    session.execute(delete(SummerPayment).where(
        SummerPayment.status.in_(["started", "failed"]),
        SummerPayment.created_at < clock.now() - timedelta(days=1),
    ))


def safe(value: str) -> str:
    """A name typed by a stranger must not run as a formula in the accountant's sheet."""
    return f"'{value}" if value.startswith(("=", "+", "-", "@", "\t", "\r")) else value


@router.get("/summer/payments.csv", dependencies=[Depends(office)])
def accountant_file(session: Session = Depends(get_session)) -> Response:
    lines: list[tuple[date, str, int, SummerPayment]] = []
    query = select(SummerPayment).where(SummerPayment.paid_on.is_not(None))
    for payment in session.scalars(query):
        assert payment.paid_on
        lines.append((payment.paid_on, "payment", payment.amount, payment))
        back = payment.refunded_on
        if payment.pay_back_id:  # the card refund failed: sent by bank, by hand
            item = session.get(PayBack, payment.pay_back_id)
            back = item.paid_on if item else None
        if back:
            lines.append((back, "refund", -payment.amount, payment))
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";", lineterminator="\r\n")
    writer.writerow(["date", "type", "amount", "parent", "child", "course_start"])
    for day, kind, amount, payment in sorted(lines, key=lambda x: (x[0], x[3].child_name, x[1])):
        writer.writerow([day, kind, amount, safe(payment.parent_name), safe(payment.child_name),
                         payment.course_start])
    return Response(
        "﻿" + out.getvalue(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="summer-payments.csv"'},
    )


HANDLERS = {"summer.held": held, "summer.joined": joined, "summer.refund": refund}
