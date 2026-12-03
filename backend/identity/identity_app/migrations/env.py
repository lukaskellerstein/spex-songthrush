from st_common.alembic_env import run

from identity_app.models import Base

run(Base.metadata)
