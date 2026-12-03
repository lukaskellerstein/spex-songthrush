"""Start one service: `python -m songthrush.common.run <service>`."""

import importlib
import logging
import sys

import uvicorn

from songthrush.common import migrations
from songthrush.common.config import Settings


def main() -> None:
    service = sys.argv[1]
    logging.basicConfig(level=logging.INFO)
    settings = Settings.from_env()
    migrations.upgrade(service, settings.database_url)
    app = importlib.import_module(f"songthrush.{service}.main").build(settings)
    uvicorn.run(app, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
