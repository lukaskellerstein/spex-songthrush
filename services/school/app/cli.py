"""`python -m app.cli <job>`."""

import sys

from songthrush_common import cli

from .config import Settings
from .jobs import jobs

if __name__ == "__main__":
    settings = Settings()
    sys.exit(cli.run(settings, jobs=jobs(settings)))
