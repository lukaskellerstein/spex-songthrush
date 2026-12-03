"""Container entry point: upgrade the database, then serve."""

import uvicorn
from alembic import command
from alembic.config import Config


def migrate(directory: str = "migrations") -> None:
    config = Config()
    config.set_main_option("script_location", directory)
    command.upgrade(config, "head")


def main() -> None:
    migrate()
    # No access log: request paths can carry personal data.
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, access_log=False)


if __name__ == "__main__":
    main()
