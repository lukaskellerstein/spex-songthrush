"""`python -m app.cli <job or command>` for every service."""

import argparse
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from sqlalchemy.orm import Session

from .config import Settings
from .db import Database
from .migrations import run_migrations
from .scheduler import Job, run_job


class CliError(Exception):
    """A refusal: its text goes to stderr and the exit code is 1."""


@dataclass(frozen=True)
class Command:
    """`run(session, args)` runs in one transaction and returns the line to print."""

    name: str
    help: str
    run: Callable[[Session, argparse.Namespace], str]
    add_arguments: Callable[[argparse.ArgumentParser], None] | None = None


def run(
    settings: Settings,
    jobs: Sequence[Job] = (),
    commands: Sequence[Command] = (),
    argv: Sequence[str] | None = None,
) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    subparsers = parser.add_subparsers(dest="command", metavar="command")
    for job in jobs:
        subparsers.add_parser(job.name, help=f"run the {job.name} job now")
    for command in commands:
        subparser = subparsers.add_parser(command.name, help=command.help)
        if command.add_arguments:
            command.add_arguments(subparser)
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 2

    run_migrations(settings.database_url, settings.migrations_dir)
    db = Database(settings.database_url)
    try:
        for job in jobs:
            if job.name == args.command:
                if not run_job(db, job):
                    raise CliError(f"{job.name} is already running")
                print(f"{job.name}: done")
                return 0
        command = next(command for command in commands if command.name == args.command)
        with db.session() as session:
            message = command.run(session, args)
        print(message)
        return 0
    except CliError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    finally:
        db.dispose()
