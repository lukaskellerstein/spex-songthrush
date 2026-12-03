from st_common.app import create_app

from . import invoicing
from .events import HANDLERS
from .models import Base
from .routes import router

app = create_app("billing", Base, [router], HANDLERS, invoicing.daily)
