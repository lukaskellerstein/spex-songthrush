"""Request fields that the joining endpoints share."""

import uuid
from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, model_validator

from songthrush_common import clock

from . import rules
from .api import Instrument, Weekday


def _line(value: str) -> str:
    value = value.strip()
    if "\x00" in value:
        raise ValueError("no NUL")
    return value


def _required(value: str) -> str:
    if not value:
        raise ValueError("required")
    return value


def _email(value: str) -> str:
    value = rules.normalise_email(value)
    if not rules.is_email(value):
        raise ValueError("not an email address")
    return value


def _birth_date(value: date) -> date:
    if not rules.birth_date_valid(value, clock.today()):
        raise ValueError("not a birth date")
    return value


PersonName = Annotated[str, Field(max_length=200), AfterValidator(_line), AfterValidator(_required)]
Phone = Annotated[str, Field(max_length=50), AfterValidator(_line), AfterValidator(_required)]
Address = Annotated[str, Field(max_length=300), AfterValidator(_line)]
FreeText = Annotated[str, Field(max_length=1000), AfterValidator(_line)]
Email = Annotated[str, Field(max_length=320), AfterValidator(_email)]
BirthDate = Annotated[date, AfterValidator(_birth_date)]
Language = Literal["cs", "en"]


class Contacts(BaseModel):
    """What the parent edits about the family."""

    parent_name: PersonName
    email: Email
    phone: Phone
    language: Language
    address: Address = ""


class ChildBody(BaseModel):
    name: PersonName
    birth_date: BirthDate
    photo_consent: bool = False


class Wishes(BaseModel):
    """What is applied for: an instrument or a group course, and what suits."""

    instrument: Instrument | None = None
    course_id: uuid.UUID | None = None
    minutes: Literal[30, 45, 60] | None = None
    days: list[Weekday] = Field(default_factory=list, max_length=7)
    times: FreeText = ""
    experience: FreeText = ""

    @model_validator(mode="after")
    def _one_target(self):
        if not rules.one_target(self.instrument, self.course_id):
            raise ValueError("an instrument or a group course, exactly one")
        return self
