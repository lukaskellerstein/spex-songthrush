from st_common.alembic_env import run

from school_app.models import Base

run(Base.metadata)
