"""Bring this service's database to the newest schema. Runs before the service starts."""
import sys
import time
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError

from .config import env


def config(directory: Path) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(directory))
    cfg.set_main_option("sqlalchemy.url", env("DATABASE_URL").replace("%", "%%"))
    return cfg


def main(package: str) -> None:
    module = __import__(package)
    engine = create_engine(env("DATABASE_URL"))
    for _ in range(60):
        try:
            engine.connect().close()
            break
        except OperationalError:
            time.sleep(1)
    command.upgrade(config(Path(module.__file__).parent / "migrations"), "head")


if __name__ == "__main__":
    main(sys.argv[1])
