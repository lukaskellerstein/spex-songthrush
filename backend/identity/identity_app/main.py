from datetime import UTC, date, datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.orm import Session

from st_common.app import create_app

from .events import HANDLERS
from .models import Base, LoginLink
from .routes import router


def daily(db: Session, today: date) -> None:
    db.execute(delete(LoginLink).where(LoginLink.expires_at < datetime.now(UTC) - timedelta(days=30)))


app = create_app("identity", Base, [router], HANDLERS, daily)
