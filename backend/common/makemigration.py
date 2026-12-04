"""For developers: write the next migration of a service from its models.

uv run python -m common.makemigration <service> "<what>"
"""

import importlib
import sys
import tempfile
from pathlib import Path

from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import MetaData

from common.events import metadata as event_metadata
from common.migrate import ROOT, alembic_config, migrate


def models_of(service: str) -> list[MetaData]:
    try:
        module = importlib.import_module(f"{service}.models")
    except ModuleNotFoundError:
        return [event_metadata]
    return [event_metadata, module.Base.metadata]


def make(service: str, message: str) -> None:
    with tempfile.TemporaryDirectory() as folder:
        url = f"sqlite:///{folder}/db"
        migrate(service, url)
        config = alembic_config(service, url)
        config.attributes["target_metadata"] = models_of(service)
        number = len(list((ROOT / service / "migrations").glob("*.py"))) + 1
        revision = f"{service}_{number:04d}"
        command.revision(
            config,
            message=message,
            autogenerate=True,
            rev_id=revision,
            version_path=str(ROOT / service / "migrations"),
            head=ScriptDirectory.from_config(config).get_current_head() or "base",
        )
        for path in (ROOT / service / "migrations").glob(f"{revision}_*.py"):
            path.rename(Path(path.parent) / f"{revision}.py")


if __name__ == "__main__":
    make(sys.argv[1], sys.argv[2])
