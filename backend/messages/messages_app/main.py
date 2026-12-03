from st_common.app import create_app

from .events import HANDLERS
from .models import Base
from .routes import router

app = create_app("messages", Base, [router], HANDLERS)
