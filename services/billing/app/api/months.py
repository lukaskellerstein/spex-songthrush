"""Closing a month and the pay file (FR-036, FR-037)."""

import csv
import io
import re
import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import MonthClose, PayLine, PayRate, TeacherCopy, shared
from app.domain import journal
from app.domain import pay as rules
from common import clock
from common.api import Tx
from common.auth import Identity, require
from common.web import ApiError, conflict, not_found

router = APIRouter()
office = require("office")


def _month(value: str) -> str:
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", value):
        raise ApiError(400, "invalid_input", fields=["month"])
    return value


def _lines(session: Session, month: str) -> list[dict[str, Any]]:
    query = select(PayLine).where(PayLine.month == month).order_by(PayLine.teacher)
    names = "teacher_id teacher individual_minutes individual_pay group_minutes group_pay".split()
    return [{n: getattr(line, n) for n in names} for line in session.scalars(query)]


@router.get("/months", dependencies=[Depends(office)])
def months(session: Tx) -> list[dict[str, Any]]:
    query = select(MonthClose).order_by(MonthClose.month.desc())
    return [
        {"month": c.month, "closed_at": c.closed_at, "lines": _lines(session, c.month)}
        for c in session.scalars(query)
    ]


@router.post("/months/{month}/close", status_code=201)
def close(
    month: str, request: Request, session: Tx, identity: Identity = Depends(office)
) -> dict[str, Any]:
    month = _month(month)
    if session.get(MonthClose, month):
        raise conflict("month_already_closed")
    # The school locks the month and says what was taught. Asked again, it says the same.
    answer = request.app.state.bus.request("school", "freeze_month", {"month": month})
    if answer.get("not_over"):
        raise conflict("month_not_over")
    if answer.get("unmarked"):
        raise conflict("lessons_unmarked", lessons=answer["unmarked"])
    taught = [
        rules.Taught(
            uuid.UUID(x["teacher_id"]), x["kind"], x["minutes"], date.fromisoformat(x["day"])
        )
        for x in answer["lessons"]
    ]
    rates = [
        rules.Rate(r.teacher_id, r.kind, r.per_hour, r.valid_from)
        for r in session.scalars(select(PayRate))
    ]
    names = dict(session.execute(select(TeacherCopy.id, TeacherCopy.name)).all())
    lines, missing = rules.pay(taught, rates)
    if missing:
        raise conflict("rate_missing", teachers=sorted({str(names.get(t, t)) for t, _ in missing}))
    session.add(MonthClose(month=month, closed_at=clock.now(), closed_by=identity.account_id))
    session.flush()
    for line in lines:
        session.add(
            PayLine(
                month=month,
                teacher_id=line.teacher,
                teacher=names.get(line.teacher, ""),
                individual_minutes=line.individual_minutes,
                individual_pay=line.individual_pay,
                group_minutes=line.group_minutes,
                group_pay=line.group_pay,
            )
        )
    session.flush()
    journal.month(session, month)
    shared.record(session, identity.account_id, "month_close", month)
    return {"month": month, "lines": _lines(session, month)}


@router.get("/months/{month}/pay.csv", dependencies=[Depends(office)])
def pay_file(month: str, session: Tx) -> Response:
    month = _month(month)
    if session.get(MonthClose, month) is None:
        raise not_found()
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";", lineterminator="\r\n")
    writer.writerow(
        ["teacher", "individual_hours", "individual_pay", "group_hours", "group_pay", "total"]
    )
    for x in _lines(session, month):
        writer.writerow(
            [
                x["teacher"],
                f"{x['individual_minutes'] / 60:.2f}",
                x["individual_pay"],
                f"{x['group_minutes'] / 60:.2f}",
                x["group_pay"],
                x["individual_pay"] + x["group_pay"],
            ]
        )
    return Response(
        out.getvalue().encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="pay-{month}.csv"'},
    )
