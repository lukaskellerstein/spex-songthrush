"""Teachers' rates (only the director sets them), month close and the pay file."""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request, Response
from pydantic import BaseModel, Field

from songthrush_common.auth import require
from songthrush_common.db import SessionDep

from . import pay

router = APIRouter(dependencies=[Depends(require("office"))])

Month = Annotated[str, Path(pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$")]
Hourly = Annotated[int, Field(ge=0, le=1_000_000)]


class RateBody(BaseModel):
    valid_from: date
    individual: Hourly
    group: Hourly


@router.get("/teacher-rates")
def teacher_rates(session: SessionDep):
    return pay.teacher_rates(session)


@router.put("/teachers/{teacher_id}/rates", dependencies=[Depends(require("director"))])
def set_rate(teacher_id: uuid.UUID, body: RateBody, session: SessionDep):
    return pay.set_rate(session, teacher_id, body.valid_from, body.individual, body.group)


@router.get("/months")
def months(session: SessionDep):
    return pay.months(session)


@router.post("/months/{month}/close")
def close(month: Month, request: Request):
    # No session of the request: `close` must hold no transaction while it asks school.
    return pay.close(request.app.state.db, request.app.state.school, month)


@router.get("/months/{month}/pay.csv")
def pay_file(month: Month, session: SessionDep):
    return Response(
        pay.csv_file(session, month),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="pay-{month}.csv"'},
    )
