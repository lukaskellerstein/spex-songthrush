"""Teachers' pay by month."""
import calendar
import csv
import io
from datetime import date

from sqlalchemy import func, select

from st_common import clock
from st_common.errors import ApiError
from st_common.events import emit

from . import invoicing
from .models import ClosedMonth, LessonFact, Rate


def set_rate(s, teacher_id: str, individual: int, group: int) -> None:
    if min(individual, group) < 0 or max(individual, group) > 100_000:
        raise ApiError("invalid", fields="rate")
    rate = s.get(Rate, teacher_id)
    if rate is None:
        s.add(Rate(teacher_id=teacher_id, individual=individual, group=group))
    else:
        rate.individual, rate.group = individual, group
    s.flush()


def bounds(year: int, month: int) -> tuple[date, date]:
    if not (2000 <= year <= 2100 and 1 <= month <= 12):
        raise ApiError("invalid", fields="month")
    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])


def month(s, year: int, month_: int) -> dict:
    first, last = bounds(year, month_)
    closed = s.get(ClosedMonth, (year, month_))
    if closed:
        return {"closed": True, "unmarked": 0, "unmarked_lessons": [], "rows": closed.rows}
    s.flush()
    teachers: dict[str, dict] = {}
    waiting: list[dict] = []
    for x in s.scalars(select(LessonFact).where(LessonFact.date >= first, LessonFact.date <= last)):
        if x.state == "unmarked":
            waiting.append({"date": x.date.isoformat(), "teacher": x.teacher_name})
        if x.state != "taught":
            continue
        row = teachers.setdefault(x.teacher_id, {"teacher_id": x.teacher_id, "teacher": x.teacher_name,
                                                 "individual_minutes": 0, "group_minutes": 0})
        row[f"{x.kind}_minutes"] += x.minutes
    for row in teachers.values():
        rate = s.get(Rate, row["teacher_id"])
        row["individual_rate"] = rate.individual if rate else None
        row["group_rate"] = rate.group if rate else None
        row["pay"] = (row["individual_minutes"] * rate.individual // 60
                      + row["group_minutes"] * rate.group // 60) if rate else None
    waiting.sort(key=lambda w: (w["date"], w["teacher"]))
    return {"closed": False, "unmarked": len(waiting), "unmarked_lessons": waiting, "rows": sorted(teachers.values(), key=lambda r: r["teacher"])}


def close(s, year: int, month_: int) -> None:
    invoicing.lock(s)
    _, last = bounds(year, month_)
    if clock.today() <= last:
        raise ApiError("month_not_over")
    now = month(s, year, month_)
    if now["closed"]:
        raise ApiError("month_closed")
    if now["unmarked"]:
        raise ApiError("month_unmarked", count=now["unmarked"])
    missing = [r["teacher"] for r in now["rows"] if r["pay"] is None]
    if missing:
        raise ApiError("rate_missing", teachers=", ".join(missing))
    s.add(ClosedMonth(year=year, month=month_, closed_on=clock.today(), rows=now["rows"]))
    emit(s, "month.closed", {"year": year, "month": month_})


def file(s, year: int, month_: int) -> str:
    """For the accountant: semicolons and decimal commas, as Czech spreadsheets expect."""
    s.flush()
    closed = s.get(ClosedMonth, (year, month_))
    if closed is None:
        raise ApiError("month_open")
    out = io.StringIO()
    w = csv.writer(out, delimiter=";", lineterminator="\r\n")
    w.writerow(["učitel", "individuální hodiny", "skupinové hodiny", "sazba individuální", "sazba skupinová",
                "odměna Kč"])
    for r in closed.rows:
        name = r["teacher"]
        if name[:1] in "=+-@":
            name = "'" + name  # never run as a spreadsheet formula
        w.writerow([name, f"{r['individual_minutes'] / 60:.2f}".replace(".", ","),
                    f"{r['group_minutes'] / 60:.2f}".replace(".", ","), r["individual_rate"], r["group_rate"],
                    r["pay"]])
    return out.getvalue()


def hours_by_month(s) -> list[dict]:
    key = func.to_char(LessonFact.date, "YYYY-MM")
    rows = s.execute(select(key, LessonFact.teacher_name, func.sum(LessonFact.minutes))
                     .where(LessonFact.state == "taught").group_by(key, LessonFact.teacher_name)
                     .order_by(key.desc(), LessonFact.teacher_name))
    return [{"month": m, "teacher": t, "hours": round(total / 60, 2)} for m, t, total in rows]
