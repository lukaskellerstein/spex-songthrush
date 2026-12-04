from alembic import context

from common.db import make_engine

engine = make_engine(context.config.attributes["database_url"])
with engine.connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
