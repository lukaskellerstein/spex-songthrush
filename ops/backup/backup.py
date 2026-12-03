"""Backups of the four databases, and the database part of a restore (PRD D9).

    serve                 make the nightly backup, and a missed one at start
    run [--before-restore]  make one now; prints its name
    list                  the backups, with date and number of families
    verify NAME           read a backup back completely
    health                0 if backups are in order (the container's healthcheck)
    recover               put back a database left renamed by an interrupted restore
    restore-databases NAME [--saved BACKUP]  load all four dumps and swap them in
                          (services stopped)
    restore-finished      forget the unfinished restore, once nothing is left to do
    erased-ids            add the erased families of the live databases to the ledger
    erased-list           print the ledger

`scripts/backup.sh` and `scripts/restore.sh` are the commands people use.

A backup is a directory `<YYYY-MM-DD_HH-MM-SS>[-before-restore]` (Prague) holding one
`pg_dump -Fc` file per database and `manifest.json`. It is written as `<name>.partial`
and renamed only after every dump was read back, so a half-made one never looks good.
Standard library only; the work is done by pg_dump, pg_restore and psql.
"""

import argparse
import contextlib
import fcntl
import hashlib
import json
import logging
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from datetime import time as day_time
from pathlib import Path
from urllib.parse import unquote, urlsplit
from zoneinfo import ZoneInfo

PRAGUE = ZoneInfo("Europe/Prague")
DATABASES = ("identity", "school", "billing", "messages")
KEEP = timedelta(days=30)  # PRD D9, A20
STALE = timedelta(hours=26)
RETRY_SECONDS = 60
POLL_SECONDS = 5

MANIFEST = "manifest.json"
STATUS = ".status.json"
LOCK = ".lock"
LEDGER = "erased-families.txt"
# There from the first swap of a restore until the restore is complete: scripts/restore.sh
# starts no service while it is, and no backup but one before a restore is made. Holds the
# name of the backup saved before the first try.
UNFINISHED = ".unfinished-restore"
# The services cannot see the file: for as long, the databases carry this comment, and a
# service neither starts on one nor reports healthy (libs/common, `UNFINISHED_RESTORE`).
MARK = "songthrush:unfinished-restore"
PARTIAL = ".partial"
BEFORE_RESTORE = "before-restore"
NAME = re.compile(r"^(\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2})(-\d+)?(-before-restore)?$")

# Where a service lists the families it has erased: (table, query).
ERASED = {
    "identity": ("erased_families", "SELECT family_id FROM erased_families"),
    "school": ("families", "SELECT id FROM families WHERE erased_at IS NOT NULL"),
    "billing": ("erased_families", "SELECT family_id FROM erased_families"),
    "messages": ("erased_families", "SELECT family_id FROM erased_families"),
}

log = logging.getLogger("songthrush.backup")


class BackupError(Exception):
    """Something could not be done; the text says what."""


class NothingChanged(BackupError):
    """A restore failed and the live databases are as they were."""


class Mixed(BackupError):
    """A restore failed half way through swapping the databases."""


@dataclass(frozen=True)
class Config:
    directory: Path
    urls: dict  # database key -> postgresql://user:password@host:port/name
    at: day_time = day_time(1, 30)  # Prague wall clock

    @classmethod
    def from_env(cls) -> "Config":
        urls = {}
        for key in DATABASES:
            urls[key] = os.environ.get(f"{key.upper()}_DATABASE_URL", "")
        hour, minute = os.environ.get("BACKUP_AT", "01:30").split(":")
        return cls(
            Path(os.environ.get("BACKUP_DIR", "/backups")),
            urls,
            day_time(int(hour), int(minute)),
        )


# --- postgres ----------------------------------------------------------------------------


def database_name(config: Config, key: str) -> str:
    return urlsplit(config.urls[key]).path.lstrip("/")


def _environment(config: Config, key: str) -> dict:
    """Connection settings for the postgres tools; no password on any command line."""
    url = urlsplit(config.urls[key])
    if not url.hostname or not url.path.lstrip("/"):
        raise BackupError(f"{key.upper()}_DATABASE_URL is not set")
    return {
        **os.environ,
        "PGHOST": url.hostname,
        "PGPORT": str(url.port or 5432),
        "PGUSER": unquote(url.username or ""),
        "PGPASSWORD": unquote(url.password or ""),
        "PGCONNECT_TIMEOUT": "10",
    }


def _tool(config: Config, key: str, arguments: list[str]) -> str:
    done = subprocess.run(
        arguments, env=_environment(config, key), capture_output=True, text=True
    )
    if done.returncode != 0:
        raise BackupError(f"{key}: {arguments[0]} failed: {done.stderr.strip()}")
    return done.stdout


def sql(config: Config, key: str, statement: str, database: str | None = None) -> list[str]:
    """Run on the server of `key`, in its database unless `database` names another."""
    output = _tool(
        config,
        key,
        ["psql", "-X", "-q", "-At", "-v", "ON_ERROR_STOP=1"]
        + ["-d", database or database_name(config, key), "-c", statement],
    )
    return output.splitlines()


def _has_table(config: Config, key: str, table: str, database: str | None = None) -> bool:
    found = sql(config, key, f"SELECT to_regclass('public.{table}') IS NOT NULL", database)
    return found == ["t"]


def read_dump(path: Path) -> None:
    """Read the whole archive, not only its table of contents."""
    done = subprocess.run(
        ["pg_restore", "-f", os.devnull, str(path)], capture_output=True, text=True
    )
    if done.returncode != 0:
        raise BackupError(f"{path.name} cannot be read: {done.stderr.strip()}")


# --- files -------------------------------------------------------------------------------


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        while block := file.read(1 << 20):
            digest.update(block)
    return digest.hexdigest()


def _sync(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _write(path: Path, text: str) -> None:
    """Appears complete or not at all."""
    temporary = path.with_name(f".{path.name}.tmp")
    with open(temporary, "w", encoding="utf-8") as file:
        file.write(text)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary, path)
    _sync(path.parent)


@contextlib.contextmanager
def locked(config: Config):
    """Keeps the nightly backup, a manual one and a restore apart."""
    try:
        config.directory.mkdir(parents=True, exist_ok=True)
        file = open(config.directory / LOCK, "a")
    except OSError as error:
        raise BackupError(f"the backup directory cannot be written: {error}") from None
    with file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log.info("waiting for another backup or restore to finish")
            fcntl.flock(file, fcntl.LOCK_EX)
        yield


def manifest_of(directory: Path) -> dict | None:
    """The manifest of a complete backup, else None."""
    try:
        manifest = json.loads((directory / MANIFEST).read_text(encoding="utf-8"))
        datetime.fromisoformat(manifest["made_at"])
        for key in DATABASES:
            entry = manifest["files"][f"{key}.dump"]
            if (directory / f"{key}.dump").stat().st_size != entry["size"]:
                return None
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return manifest


def backups(config: Config) -> list[tuple[str, dict | None]]:
    """Every finished backup directory, oldest first; the manifest is None if it is
    incomplete."""
    try:
        entries = [p for p in config.directory.iterdir() if p.is_dir() and NAME.match(p.name)]
    except OSError:
        return []
    return sorted(
        ((p.name, manifest_of(p)) for p in entries),
        key=lambda item: (_made_at(*item), item[0]),
    )


def _made_at(name: str, manifest: dict | None) -> datetime:
    if manifest is not None:
        return datetime.fromisoformat(manifest["made_at"])
    stamp = NAME.match(name).group(1)
    try:
        return datetime.strptime(stamp, "%Y-%m-%d_%H-%M-%S").replace(tzinfo=PRAGUE)
    except ValueError:
        return datetime.now(UTC)


def newest_good(config: Config) -> datetime | None:
    made = [_made_at(name, manifest) for name, manifest in backups(config) if manifest]
    return max(made, default=None)


def check_files(directory: Path, manifest: dict) -> None:
    for key in DATABASES:
        name = f"{key}.dump"
        if _sha256(directory / name) != manifest["files"][name]["sha256"]:
            raise BackupError(f"{name} is damaged: its checksum is wrong")


def verify(config: Config, name: str) -> dict:
    """The manifest of the backup after every dump was checked and read."""
    if not NAME.match(name):
        raise BackupError(f"there is no backup {name!r} (see the list of backups)")
    directory = config.directory / name
    if not directory.is_dir():
        raise BackupError(f"there is no backup {name}")
    manifest = manifest_of(directory)
    if manifest is None:
        raise BackupError(f"backup {name} is incomplete or damaged")
    try:
        check_files(directory, manifest)
        for key in DATABASES:
            read_dump(directory / f"{key}.dump")
    except OSError as error:
        raise BackupError(f"backup {name} cannot be read: {error}") from None
    return manifest


# --- the ledger of erased families -------------------------------------------------------


def ledger(config: Config) -> list[uuid.UUID]:
    try:
        lines = (config.directory / LEDGER).read_text(encoding="utf-8").split()
    except FileNotFoundError:
        return []
    found = []
    for line in lines:
        with contextlib.suppress(ValueError):
            found.append(uuid.UUID(line))
    return found


def record_erased(config: Config) -> list[str]:
    """Add what the live databases say is erased; ids are never removed (personal data
    is not in the file). Returns what could not be read."""
    found: set[uuid.UUID] = set()
    problems = []
    for key in DATABASES:
        table, query = ERASED[key]
        try:
            if _has_table(config, key, table):
                found |= {uuid.UUID(line) for line in sql(config, key, query)}
        except (BackupError, ValueError) as error:
            problems.append(str(error))
    new = sorted(found - set(ledger(config)), key=str)
    if new:
        path = config.directory / LEDGER
        before = path.read_text(encoding="utf-8") if path.exists() else ""
        if before and not before.endswith("\n"):
            before += "\n"
        _write(path, before + "".join(f"{family}\n" for family in new))
    return problems


# --- making a backup ---------------------------------------------------------------------

_NOT_FINISHED = (
    "a restore did not finish: no backup is made and none removed; "
    "run scripts/restore.sh again"
)


def _new_name(config: Config, now: datetime, kind: str) -> str:
    stamp = now.astimezone(PRAGUE).strftime("%Y-%m-%d_%H-%M-%S")
    suffix = f"-{BEFORE_RESTORE}" if kind == BEFORE_RESTORE else ""
    name, number = f"{stamp}{suffix}", 1
    while (config.directory / name).exists():
        number += 1
        name = f"{stamp}-{number}{suffix}"
    return name


def _dump_all(config: Config, directory: Path) -> None:
    """All four at once, so that little differs between the services."""
    running = {}
    try:
        for key in DATABASES:
            running[key] = subprocess.Popen(
                ["pg_dump", "-Fc", "-f", str(directory / f"{key}.dump")]
                + ["-d", database_name(config, key)],
                env=_environment(config, key),
                stderr=subprocess.PIPE,
                text=True,
            )
        failed = []
        for key, process in running.items():
            _, errors = process.communicate()
            if process.returncode != 0:
                failed.append(f"{key}: {errors.strip()}")
    finally:
        for process in running.values():
            if process.poll() is None:
                process.kill()
                process.communicate()
    if failed:
        raise BackupError("dump failed: " + "; ".join(failed))


def _families(config: Config) -> int:
    if not _has_table(config, "school", "families"):
        return 0
    return int(sql(config, "school", "SELECT count(*) FROM families WHERE erased_at IS NULL")[0])


def _make(config: Config, kind: str, now: datetime) -> str:
    name = _new_name(config, now, kind)
    partial = config.directory / f"{name}{PARTIAL}"
    partial.mkdir()
    try:
        _dump_all(config, partial)
        files = {}
        for key in DATABASES:
            path = partial / f"{key}.dump"
            read_dump(path)
            _sync(path)
            files[path.name] = {"size": path.stat().st_size, "sha256": _sha256(path)}
        manifest = {
            "made_at": now.isoformat(),
            "kind": kind,
            "families": _families(config),
            "files": files,
        }
        _write(partial / MANIFEST, json.dumps(manifest, indent=2) + "\n")
        os.rename(partial, config.directory / name)
        _sync(config.directory)
    finally:
        shutil.rmtree(partial, ignore_errors=True)
    return name


def _set_status(config: Config, ok: bool, message: str) -> None:
    status = {"ok": ok, "at": datetime.now(UTC).isoformat(), "message": message}
    try:
        _write(config.directory / STATUS, json.dumps(status) + "\n")
    except OSError as error:  # `health` finds an unwritable directory by itself
        log.error("the status cannot be written: %s", error)


def _remove_partials(config: Config) -> None:
    """Left by a backup that was killed; under the lock none is being written."""
    for path in config.directory.glob(f"*{PARTIAL}"):
        shutil.rmtree(path, ignore_errors=True)


def apply_retention(config: Config, now: datetime) -> list[str]:
    """Remove backups 30 days old or older, but never the newest good one (nor the newest
    good one that is not a before-restore copy)."""
    found = backups(config)
    keep = set()
    for wanted in (lambda m: True, lambda m: m.get("kind") != BEFORE_RESTORE):
        for name, manifest in reversed(found):
            if manifest is None or not wanted(manifest):
                continue
            try:
                check_files(config.directory / name, manifest)
            except (OSError, BackupError):
                continue
            keep.add(name)
            break
    removed = []
    for name, manifest in found:
        if name not in keep and now - _made_at(name, manifest) >= KEEP:
            try:
                shutil.rmtree(config.directory / name)
            except OSError as error:
                log.error("old backup %s cannot be removed: %s", name, error)
                continue
            log.info("removed old backup %s", name)
            removed.append(name)
    return removed


def make_backup(config: Config, kind: str = "manual", now: datetime | None = None) -> str:
    """Make one, record the outcome and remove old ones; returns the name.

    Before a restore nothing is removed: the backup being restored may be an old one.
    """
    with locked(config):
        now = now or datetime.now(UTC)
        # A backup of half-restored databases would look like any other, and old good
        # ones would age out behind it.
        if kind != BEFORE_RESTORE and (config.directory / UNFINISHED).exists():
            raise BackupError(_NOT_FINISHED)
        _remove_partials(config)
        try:
            for problem in record_erased(config):
                log.warning("erased families not read: %s", problem)
            name = _make(config, kind, now)
        except (OSError, BackupError) as error:
            _set_status(config, False, str(error))
            raise BackupError(str(error)) from None
        else:
            _set_status(config, True, name)
            log.info("backup %s made and read back", name)
            return name
        finally:
            if kind != BEFORE_RESTORE:
                apply_retention(config, now)


# --- schedule and health -----------------------------------------------------------------


def last_scheduled(now: datetime, at: day_time) -> datetime:
    """The latest moment the nightly backup was due, at or before `now`."""
    today = now.astimezone(PRAGUE).date()
    moment = datetime.combine(today, at, PRAGUE)
    if moment > now:
        moment = datetime.combine(today - timedelta(days=1), at, PRAGUE)
    return moment


def _status(config: Config) -> dict | None:
    try:
        return json.loads((config.directory / STATUS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def due(config: Config, now: datetime) -> bool:
    """Whether to make a backup now: one was missed, or the last one failed."""
    status = _status(config)
    if status is not None and not status.get("ok"):
        return True
    newest = newest_good(config)
    return newest is None or newest < last_scheduled(now, config.at)


def health(config: Config, now: datetime) -> tuple[bool, str]:
    try:
        with tempfile.TemporaryFile(dir=config.directory) as file:
            file.write(b"x")
    except OSError as error:
        return False, f"the backup directory cannot be written: {error}"
    if (config.directory / UNFINISHED).exists():
        return False, _NOT_FINISHED
    status = _status(config)
    if status is not None and not status.get("ok"):
        return False, f"the last backup failed: {status.get('message')}"
    newest = newest_good(config)
    if newest is None:
        return False, "there is no backup yet"
    if now - newest > STALE:
        return False, f"the newest backup is too old: {newest.isoformat()}"
    return True, f"the newest backup is from {newest.isoformat()}"


def serve(config: Config) -> None:
    log.info("backups every night at %s (Europe/Prague)", config.at.strftime("%H:%M"))
    retry_at = 0.0
    while True:
        try:
            if time.monotonic() >= retry_at and due(config, datetime.now(UTC)):
                make_backup(config, "nightly")
        except Exception as error:  # the loop must outlive anything
            log.error("BACKUP FAILED: %s", error)
            retry_at = time.monotonic() + RETRY_SECONDS
        time.sleep(POLL_SECONDS)


# --- restoring the databases -------------------------------------------------------------


def _quoted(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _exists(config: Config, key: str, database: str) -> bool:
    literal = database.replace("'", "''")
    query = f"SELECT 1 FROM pg_database WHERE datname = '{literal}'"
    return sql(config, key, query, "postgres") == ["1"]


def _drop(config: Config, key: str, database: str) -> None:
    sql(config, key, f"DROP DATABASE IF EXISTS {_quoted(database)} WITH (FORCE)", "postgres")


def _rename(config: Config, key: str, renames: list[tuple[str, str]]) -> None:
    """All of them or none, after closing whatever is still connected."""
    names = ", ".join("'" + old.replace("'", "''") + "'" for old, _ in renames)
    close = (
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
        f"WHERE datname IN ({names}) AND pid <> pg_backend_pid()"
    )
    statements = "; ".join(
        f"ALTER DATABASE {_quoted(old)} RENAME TO {_quoted(new)}" for old, new in renames
    )
    for attempt in range(5):
        try:
            sql(config, key, close, "postgres")
            sql(config, key, f"BEGIN; {statements}; COMMIT", "postgres")
            return
        except BackupError:
            if attempt == 4:
                raise
            time.sleep(1)


def recover(config: Config) -> list[str]:
    """A database that is missing but kept as `<name>_old` gets its name back."""
    recovered = []
    for key in DATABASES:
        name = database_name(config, key)
        if not _exists(config, key, name) and _exists(config, key, f"{name}_old"):
            _rename(config, key, [(f"{name}_old", name)])
            recovered.append(key)
            log.warning("%s: put back the database an interrupted restore had renamed", key)
    return recovered


def _prepare(config: Config, key: str, database: str) -> None:
    """What a restored database must be before a service sees it."""
    if _has_table(config, key, "outbox", database):
        # The stream is deleted with the replaced state; every event of the backup is
        # published again, and each consumer's inbox skips what it had handled.
        sql(config, key, "UPDATE outbox SET published_at = NULL", database)
    if key != "identity":
        return
    # Nobody stays signed in, and no old link works (nor is it sent again).
    for table in ("sessions", "signin_links"):
        if _has_table(config, key, table, database):
            sql(config, key, f"DELETE FROM {table}", database)
    if _has_table(config, key, "outbox", database):
        sql(config, key, "DELETE FROM outbox WHERE type = 'identity.signin_link_requested'",
            database)


def _load(config: Config, key: str, dump: Path) -> None:
    """The dump into a new database `<name>_restore`, beside the live one."""
    new = f"{database_name(config, key)}_restore"
    _drop(config, key, new)
    sql(config, key, f"CREATE DATABASE {_quoted(new)} TEMPLATE template0", "postgres")
    _tool(
        config,
        key,
        ["pg_restore", "--exit-on-error", "--single-transaction", "-d", new, str(dump)],
    )
    _prepare(config, key, new)


def _discard_loaded(config: Config) -> None:
    for key in DATABASES:
        try:
            _drop(config, key, f"{database_name(config, key)}_restore")
        except BackupError as error:
            log.warning("a half loaded database was left behind: %s", error)


def _swap(config: Config, key: str) -> None:
    name = database_name(config, key)
    _rename(config, key, [(name, f"{name}_old"), (f"{name}_restore", name)])


def _swap_back(config: Config, key: str) -> None:
    name = database_name(config, key)
    _rename(config, key, [(name, f"{name}_restore"), (f"{name}_old", name)])


def _mark_databases(config: Config, unfinished: bool) -> None:
    """Put the mark on every live database and every one loaded beside it, or take it off.
    A comment stays with its database through a rename."""
    value = f"'{MARK}'" if unfinished else "NULL"
    for key in DATABASES:
        name = database_name(config, key)
        for database in (name, f"{name}_restore"):
            if _exists(config, key, database):
                sql(config, key, f"COMMENT ON DATABASE {_quoted(database)} IS {value}", "postgres")


def _forget_unfinished(config: Config) -> None:
    """The marks first: while the file is there the restore counts as unfinished."""
    _mark_databases(config, False)
    (config.directory / UNFINISHED).unlink(missing_ok=True)


def _undone(config: Config) -> None:
    """A first try that changed nothing leaves no trace; if even that fails, it stays
    recorded as unfinished."""
    try:
        _forget_unfinished(config)
    except (BackupError, OSError) as error:
        log.error("the unfinished restore stays recorded: %s", error)


def restore_databases(config: Config, name: str, saved: str = "") -> None:
    """All four databases become those of the backup, or none does.

    The services must be stopped. Every dump is loaded beside the live database first;
    only when all four succeeded are they swapped in by renaming. The restore is recorded
    as unfinished before the first swap; `saved` is the backup made just before.
    """
    with locked(config):
        verify(config, name)
        marker = config.directory / UNFINISHED
        unfinished = marker.exists()  # an earlier try ended half way
        try:
            recover(config)
            for key in DATABASES:
                old = f"{database_name(config, key)}_old"
                if not unfinished:
                    _drop(config, key, old)
                elif _exists(config, key, old):
                    # It may be the only copy of what was there before the first try.
                    aside = f"{old}_{datetime.now(PRAGUE):%Y%m%d_%H%M%S}"
                    _rename(config, key, [(old, aside)])
                    log.warning("%s: the earlier data is kept as database %s", key, aside)
                log.info("loading %s", key)
                _load(config, key, config.directory / name / f"{key}.dump")
            if not unfinished:
                _write(marker, f"{saved}\n")
            _mark_databases(config, True)
        except (BackupError, OSError) as error:
            _discard_loaded(config)
            if not unfinished:
                _undone(config)
            raise NothingChanged(str(error)) from None
        swapped = []
        try:
            for key in DATABASES:
                _swap(config, key)
                swapped.append(key)
        except (BackupError, OSError) as error:
            stuck = []
            for key in reversed(swapped):
                try:
                    _swap_back(config, key)
                except (BackupError, OSError) as again:
                    log.error("%s", again)
                    stuck.append(key)
            if stuck:
                raise Mixed(
                    f"{error}. These databases hold the BACKUP: {', '.join(stuck)}; the "
                    "others are as before. The earlier data of each is in <name>_old."
                ) from None
            _discard_loaded(config)
            if not unfinished:
                _undone(config)
            raise NothingChanged(str(error)) from None
        for key in DATABASES:
            try:
                _drop(config, key, f"{database_name(config, key)}_old")
            except BackupError as error:
                log.warning("the replaced database was left behind: %s", error)
        log.info("all four databases are now those of %s", name)


# --- command line ------------------------------------------------------------------------


def _describe(name: str, manifest: dict | None) -> str:
    if manifest is None:
        return f"{name}  incomplete or damaged, cannot be restored"
    made = datetime.fromisoformat(manifest["made_at"]).astimezone(PRAGUE)
    note = "  (state before a restore)" if manifest.get("kind") == BEFORE_RESTORE else ""
    return f"{name}  made {made:%d.%m.%Y %H:%M}  families: {manifest.get('families')}{note}"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="backup.py")
    commands = parser.add_subparsers(dest="command", required=True)
    plain = ("serve", "list", "health", "recover", "erased-ids", "erased-list")
    for command in (*plain, "restore-finished"):
        commands.add_parser(command)
    commands.add_parser("run").add_argument("--before-restore", action="store_true")
    commands.add_parser("verify").add_argument("name")
    restore = commands.add_parser("restore-databases")
    restore.add_argument("name")
    restore.add_argument("--saved", default="")
    return parser


def main(argv: list[str] | None = None, config: Config | None = None) -> int:
    args = _parser().parse_args(argv)
    config = config or Config.from_env()
    try:
        if args.command == "serve":
            serve(config)
        elif args.command == "run":
            print(make_backup(config, BEFORE_RESTORE if args.before_restore else "manual"))
        elif args.command == "list":
            found = backups(config)
            for name, manifest in found:
                print(_describe(name, manifest))
            if not found:
                print("There is no backup yet.")
        elif args.command == "verify":
            print(_describe(args.name, verify(config, args.name)))
        elif args.command == "health":
            ok, message = health(config, datetime.now(UTC))
            print(message)
            return 0 if ok else 1
        elif args.command == "recover":
            recover(config)
        elif args.command == "erased-ids":
            with locked(config):
                for problem in record_erased(config):
                    log.warning("erased families not read: %s", problem)
        elif args.command == "erased-list":
            for family in ledger(config):
                print(family)
        elif args.command == "restore-databases":
            restore_databases(config, args.name, args.saved)
        elif args.command == "restore-finished":
            with locked(config):
                _forget_unfinished(config)
    except Mixed as error:
        log.error("RESTORE FAILED HALF WAY: %s", error)
        return 4
    except NothingChanged as error:
        log.error("RESTORE FAILED, the live databases are unchanged: %s", error)
        return 3
    except (BackupError, OSError) as error:
        log.error("%s", error)
        return 1
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))  # also as the first process
    sys.exit(main())
