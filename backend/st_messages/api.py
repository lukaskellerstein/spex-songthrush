from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select

from st_common import auth
from st_common.app import Db
from st_common.errors import ApiError

from . import service
from .models import Contact, Message

router = APIRouter(prefix="/api/messages")


def row(obj) -> dict:
    return {c.name: getattr(obj, c.name) for c in obj.__table__.columns}


@router.get("/me/preferences")
def mine(s: Db, who=Depends(auth.parent)):
    return service.preferences(s, who.family_id)


@router.put("/me/preferences")
def change(body: dict[str, bool], s: Db, who=Depends(auth.parent)):
    service.set_preferences(s, who.family_id, body)
    return service.preferences(s, who.family_id)


@router.get("/me/export")
def export(s: Db, who=Depends(auth.parent)):
    contact = s.get(Contact, who.family_id)
    sent = s.scalars(select(Message).where(Message.family_id == who.family_id).order_by(Message.at))
    return {"contact": row(contact) if contact else None, "choices": service.preferences(s, who.family_id),
            "messages": [row(m) for m in sent]}


class Bulk(BaseModel):
    audience: Literal["teacher", "course", "school"]
    id: str | None = None
    subject_cs: str = Field(min_length=1, max_length=200)
    body_cs: str = Field(min_length=1, max_length=20000)
    subject_en: str = Field(min_length=1, max_length=200)
    body_en: str = Field(min_length=1, max_length=20000)


@router.post("/bulk")
def bulk(body: Bulk, s: Db, who=Depends(auth.staff)):
    if body.audience != "school" and not body.id:
        raise ApiError("invalid", fields="id")
    return {"families": service.bulk(s, body.audience, body.id, body.model_dump())}


@router.get("/log")
def log(s: Db, who=Depends(auth.staff)):
    rows = s.scalars(select(Message).where(Message.category != "signin").order_by(Message.at.desc()).limit(200))
    return [row(m) for m in rows]
