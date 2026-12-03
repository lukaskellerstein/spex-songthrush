"""`python -m app.cli <job or command>`."""

import argparse
import sys
import uuid

from sqlalchemy.orm import Session

from songthrush_common import cli, events

from . import privacy
from .config import Settings
from .jobs import jobs


def erase_listed(session: Session, args: argparse.Namespace) -> str:
    """Family ids on standard input, one per line (scripts/restore.sh)."""
    try:
        family_ids = [uuid.UUID(line) for line in sys.stdin.read().split()]
    except ValueError:
        raise cli.CliError("the list must hold family ids, one per line") from None
    count = privacy.erase_listed(session, family_ids)
    return f"erased again: {count} of {len(family_ids)} listed families"


def commands(settings: Settings) -> list[cli.Command]:
    def delete_stream(session: Session, args: argparse.Namespace) -> str:
        """Only for a restore, with every service stopped."""
        try:
            there = events.delete_stream(settings.nats_url)
        except Exception as error:
            raise cli.CliError(
                f"the event stream cannot be deleted: {type(error).__name__}"
            ) from None
        return "event stream deleted" if there else "there was no event stream"

    return [
        cli.Command(
            "erase-listed", "erase again the families listed on standard input", erase_listed
        ),
        cli.Command("delete-stream", "delete the event stream (restore only)", delete_stream),
    ]


def main(argv: list[str] | None = None, settings: Settings | None = None) -> int:
    settings = settings or Settings()
    return cli.run(settings, jobs=jobs(settings), commands=commands(settings), argv=argv)


if __name__ == "__main__":
    sys.exit(main())
