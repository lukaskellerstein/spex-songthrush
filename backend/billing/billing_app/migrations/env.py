from st_common.alembic_env import run

from billing_app.models import Base

run(Base.metadata)
