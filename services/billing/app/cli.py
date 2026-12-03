"""`python -m app.cli <job or command>`."""

import argparse
import sys

from sqlalchemy.orm import Session

from songthrush_common import cli

from . import payments
from .config import Settings
from .jobs import jobs


def hold_reminders(session: Session, args: argparse.Namespace) -> str:
    """Run by `scripts/restore.sh`: the restored books may lack payments."""
    payments.hold(session)
    return (
        "Reminders and new blocks are held until the office loads a bank statement"
        " or lifts the hold."
    )


COMMANDS = [
    cli.Command("hold-reminders", "send no reminder and block no family", hold_reminders)
]

if __name__ == "__main__":
    settings = Settings()
    sys.exit(cli.run(settings, jobs=jobs(settings), commands=COMMANDS))
