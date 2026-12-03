#!/bin/sh
# Developer tool: writes a new migration from the models, using a throw-away database.
# usage: ops/make-migration.sh <service> <name>     (needs compose.test.yaml running)
set -eu
cd "$(dirname "$0")/../services/$1"
uv run python - "$1" "$2" <<'PY'
import sys
from alembic import command
from alembic.config import Config
from common import testing

service, name = sys.argv[1], sys.argv[2]
db = testing.fresh_database("migration", migrations="migrations")
config = Config()
config.set_main_option("script_location", "migrations")
config.set_main_option("sqlalchemy.url", db.engine.url.render_as_string(hide_password=False))
config.set_main_option("file_template", "%%(slug)s")
command.revision(config, message=name, autogenerate=True, rev_id=name)
PY
