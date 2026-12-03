"""Teachers' pay, month by month."""
import csv
import io
from collections import defaultdict
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from st_common import clock, events
from st_common.errors import AppError

from . import money
from .models import LessonRecord, MonthClose, Rate, Teacher


def bounds(month: str) -> tuple[date, date]:
    try:
        year, number = (int(x) for x in month.split("-"))
        first = date(year, number, 1)
    except ValueError:
        raise AppError("bad_month", 422) from None
    return first, date(year + number // 12, number % 12 + 1, 1)


def _lessons(db: Session, month: str) -> list[LessonRecord]:
    first, after = bounds(month)
    return list(db.scalars(select(LessonRecord).where(
        LessonRecord.date >= first, LessonRecord.date < after, LessonRecord.deleted.is_(False))))


def month_view(db: Session, month: str) -> dict:
    """A closed month shows the numbers kept at closing; an open one is counted now."""
    closed = db.get(MonthClose, month)
    if closed:
        return {"month": month, "closed": True, "closed_at": closed.closed_at.isoformat(),
                "closed_by": closed.closed_by, "unmarked": [], "rows": closed.rows}
    minutes: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    unmarked = []
    for x in _lessons(db, month):
        if x.cancelled:
            continue  # a lesson that was cancelled does not count
        if not x.marked:
            unmarked.append({"date": x.date.isoformat(), "teacher_id": x.teacher_id, "course": x.course})
            continue
        minutes[x.teacher_id][0 if x.course.get("instrument") else 1] += x.duration
    names = {t.id: t.name for t in db.scalars(select(Teacher))}
    rates = {r.teacher_id: r for r in db.scalars(select(Rate))}
    rows = []
    for teacher_id, (individual, group) in sorted(minutes.items(), key=lambda x: names.get(x[0], "")):
        rate = rates.get(teacher_id)
        rows.append({
            "teacher_id": teacher_id, "teacher": names.get(teacher_id, teacher_id),
            "individual_minutes": individual, "group_minutes": group,
            "individual_rate": rate and rate.individual, "group_rate": rate and rate.group,
            "pay": rate and money.teacher_pay(individual, group, rate.individual, rate.group)})
    for row in unmarked:
        row["teacher"] = names.get(row["teacher_id"], row["teacher_id"])
    return {"month": month, "closed": False, "unmarked": sorted(unmarked, key=lambda x: x["date"]),
            "rows": rows}


def close(db: Session, month: str, by: str) -> None:
    _, after = bounds(month)
    if after > clock.today():
        raise AppError("month_not_over")
    if db.get(MonthClose, month):
        raise AppError("month_closed", month=month)
    view = month_view(db, month)
    if view["unmarked"]:
        raise AppError("lessons_unmarked", count=len(view["unmarked"]))
    without = [r["teacher"] for r in view["rows"] if r["pay"] is None]
    if without:
        raise AppError("rate_missing", teachers=", ".join(without))
    db.add(MonthClose(month=month, closed_by=by, rows=view["rows"]))
    events.publish(db, "billing.month.closed", {"month": month})


def _cell(value) -> str:
    text = str(value)
    # A spreadsheet must not read a name as a formula.
    return "'" + text if text[:1] in "=+-@" else text


def _hours(minutes: int) -> str:
    return f"{minutes / 60:.2f}".replace(".", ",")


def export(db: Session, month: str) -> str:
    closed = db.get(MonthClose, month)
    if not closed:
        raise AppError("month_not_closed")
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";")
    writer.writerow(["měsíc", "učitel", "hodiny individuální", "sazba individuální", "hodiny skupinové",
                     "sazba skupinová", "hodiny celkem", "odměna CZK"])
    for r in closed.rows:
        writer.writerow([month, _cell(r["teacher"]), _hours(r["individual_minutes"]), r["individual_rate"],
                         _hours(r["group_minutes"]), r["group_rate"],
                         _hours(r["individual_minutes"] + r["group_minutes"]), r["pay"]])
    return "﻿" + out.getvalue()
