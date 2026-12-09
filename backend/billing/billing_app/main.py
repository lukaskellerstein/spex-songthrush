from datetime import date

from sqlalchemy.orm import Session

from st_common.app import create_app

from . import invoicing, summer
from .events import HANDLERS
from .models import Base
from .routes import router

def daily(db: Session, today: date) -> None:
    invoicing.daily(db, today)
    db.commit()
    summer.daily(db, today)


app = create_app("billing", Base, [router], HANDLERS, daily)
