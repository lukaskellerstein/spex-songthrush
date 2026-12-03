"""`python -m app.cli <job>`."""

import sys

from songthrush_common import cli

from .config import Settings
from .email import make_sender
from .jobs import jobs
from .sms import make_sms_sender

if __name__ == "__main__":
    settings = Settings()
    sys.exit(cli.run(settings, jobs=jobs(make_sender(settings), make_sms_sender(settings))))
