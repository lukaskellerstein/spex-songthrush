"""Bring one service's database up to date: python -m common.migrate <service>"""

import os
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config

ROOT = Path(__file__).resolve().parent.parent


def migrate(service: str, database_url: str) -> None:
    config = Config()
    config.set_main_option("script_location", str(ROOT / "common" / "alembic"))
    config.set_main_option("version_locations", str(ROOT / service / "migrations"))
    config.set_main_option("path_separator", "os")
    config.attributes["database_url"] = database_url
    command.upgrade(config, "head")


if __name__ == "__main__":
    migrate(sys.argv[1], os.environ["DATABASE_URL"])
