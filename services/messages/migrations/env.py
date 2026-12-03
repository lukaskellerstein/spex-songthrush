from app.db.models import Base
from common import migrate

migrate.run("messages", Base.metadata)
