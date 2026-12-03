from pathlib import Path

from alembic import command
from alembic.config import Config

PACKAGE = Path(__file__).resolve().parent.parent


def upgrade(service: str, database_url: str) -> None:
    """Bring the service's own database up to date."""
    config = Config()
    config.set_main_option("script_location", str(PACKAGE / "common" / "migrate"))
    config.set_main_option("version_locations", str(PACKAGE / service / "migrations"))
    config.set_main_option("path_separator", "os")
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    command.upgrade(config, "head")
