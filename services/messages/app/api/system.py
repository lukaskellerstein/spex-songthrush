"""Whether last night's backup worked (FR-048)."""

import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends

from common.auth import require

router = APIRouter(dependencies=[Depends(require("office"))])
OVERDUE = timedelta(hours=26)  # a day, and room for a slow night


def read_status(path: Path, now: datetime) -> dict[str, Any]:
    try:
        stored = json.loads(path.read_text())
    except (OSError, ValueError):
        return {"ok": False, "last_ok": None, "at": None, "error": None, "overdue": True}
    last = datetime.fromisoformat(stored["last_ok"]) if stored.get("last_ok") else None
    return {
        "ok": bool(stored.get("ok")),
        "at": stored.get("at"),
        "last_ok": stored.get("last_ok") or None,
        "error": stored.get("error") or None,
        "overdue": last is None or now - last > OVERDUE,
    }


@router.get("/system-status")
def system_status() -> dict[str, Any]:
    path = Path(os.environ.get("BACKUP_STATUS_FILE", "/backup-status/status.json"))
    # The real time: backups do not follow the test clock.
    return {"backup": read_status(path, datetime.now().astimezone())}
