"""The numbers, for the director and the office."""

import uuid
from datetime import date

from fastapi import APIRouter

from songthrush_common import clock
from songthrush_common.db import SessionDep
from songthrush_common.errors import ApiError

from . import numbers
from .api import Office
from .models import Term

router = APIRouter()


@router.get("/numbers", dependencies=Office)
def read_numbers(session: SessionDep, term_id: uuid.UUID | None = None, week: date | None = None):
    if term_id is not None and session.get(Term, term_id) is None:
        raise ApiError(404, "term_not_found", "No such term")
    week = week or clock.today()
    if not date(1900, 1, 1) <= week <= date(2999, 1, 1):
        raise ApiError(422, "invalid_request", "Not a school week", fields=["query.week"])
    return numbers.collect(session, term_id, week)
