from datetime import date

from sqlalchemy.orm import Session

from st_common.app import create_app

from . import families, joining
from .events import HANDLERS
from .models import Base
from .routes import routers


def daily(db: Session, today: date) -> None:
    joining.expire_continuations(db, today)
    families.purge(db, today)


app = create_app("school", Base, routers, HANDLERS, daily)
