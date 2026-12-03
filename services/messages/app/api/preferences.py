import uuid

from fastapi import APIRouter, Depends

from app.db.models import Preference
from app.domain import families, preferences
from common.api import Tx
from common.auth import Identity, require
from common.web import ApiError

router = APIRouter()
parent = require("parent")


def _all(session: Tx, family_id: uuid.UUID) -> dict[str, bool]:
    chosen = families.choices(session, family_id)
    return {topic: preferences.wanted(topic, chosen) for topic in preferences.CHOOSABLE}


@router.get("/my/preferences")
def read(session: Tx, identity: Identity = Depends(parent)) -> dict[str, bool]:
    return _all(session, uuid.UUID(identity.family_id))


@router.put("/my/preferences")
def change(
    body: dict[str, bool], session: Tx, identity: Identity = Depends(parent)
) -> dict[str, bool]:
    unknown = sorted(set(body) - set(preferences.CHOOSABLE))
    if unknown:
        raise ApiError(400, "invalid_input", fields=unknown)
    family_id = uuid.UUID(identity.family_id)
    for topic, on in body.items():
        session.merge(Preference(family_id=family_id, topic=topic, on=on))
    session.flush()
    return _all(session, family_id)
