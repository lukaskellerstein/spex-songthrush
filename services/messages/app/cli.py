"""`python -m app.cli <job>`."""

import sys

from songthrush_common import cli

from .config import Settings
from .jobs import JOBS

if __name__ == "__main__":
    sys.exit(cli.run(Settings(), jobs=JOBS))
