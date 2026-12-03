from st_common.alembic_env import run

from messages_app.models import Base

run(Base.metadata)
