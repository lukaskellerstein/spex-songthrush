"""A parent downloads everything the four services keep about the family: one zip of
JSON, one file for each service."""

import io
import json
import logging
import zipfile

import httpx
from fastapi import APIRouter, Depends, Request, Response

from songthrush_common import clock
from songthrush_common.auth import Principal, require
from songthrush_common.client import ServiceError
from songthrush_common.errors import ApiError

from . import privacy
from .models import Family

log = logging.getLogger("songthrush.privacy")

router = APIRouter()

SERVICES = ("identity", "billing", "messages")


@router.get("/family/export")
def export_family(request: Request, principal: Principal = Depends(require("parent"))):
    """The family is the token's, never a request value. All of it or nothing: if one
    service cannot answer there is no file."""
    # Its own transaction, closed before the others are asked.
    with request.app.state.db.session() as session:
        family = (
            session.get(Family, principal.family_id) if principal.family_id else None
        )
        if family is None or family.erased_at is not None:
            raise ApiError(404, "family_not_found", "No family for this account")
        family_id = family.id
        parts = {"school": privacy.export(session, family)}
    for name in SERVICES:
        client = getattr(request.app.state, name)
        try:
            parts[name] = client.get(f"/internal/families/{family_id}/export")
        except (httpx.HTTPError, ServiceError, ValueError) as error:
            log.warning("export: %s did not answer: %s", name, type(error).__name__)
            raise ApiError(503, "service_unavailable", "A service is out of reach") from None
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in ("identity", "school", "billing", "messages"):
            text = json.dumps(parts[name], ensure_ascii=False, indent=2)
            archive.writestr(f"{name}.json", text)
    filename = f"songthrush-data-{clock.today().isoformat()}.zip"
    return Response(
        buffer.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
