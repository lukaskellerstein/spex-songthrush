"""Unpaid invoices and what they come to (FR-042)."""

from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.api.invoices import describe
from app.db.models import Invoice
from app.domain import accounts
from common.api import Tx
from common.auth import require

router = APIRouter(prefix="/reports", dependencies=[Depends(require("office"))])


@router.get("/unpaid")
def unpaid(session: Tx) -> dict[str, Any]:
    query = select(Invoice).where(Invoice.state == "issued").order_by(Invoice.due_on)
    found = [i for i in session.scalars(query) if accounts.owed(session, i) > 0]
    total = sum((accounts.owed(session, i) for i in found), Decimal(0))
    return {"invoices": [describe(session, i) for i in found], "total_owed": str(total)}
