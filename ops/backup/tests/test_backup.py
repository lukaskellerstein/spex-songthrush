"""The backup tool against a real Postgres: a dump and restore round trip, what a failure
leaves behind, retention, the schedule, health and the ledger of erased families."""

import json
import os
import shutil
import tempfile
import unittest
import uuid
from datetime import UTC, datetime, timedelta
from datetime import time as day_time
from pathlib import Path
from unittest import mock
from urllib.parse import urlsplit

import backup

SERVER = urlsplit(os.environ["TEST_DATABASE_URL"])
ERASED_LATER = str(uuid.uuid4())
ERASED_BEFORE = str(uuid.uuid4())

# The tables the tool knows about, as the services have them.
SCHEMA = {
    "identity": [
        "CREATE TABLE sessions (n int)",
        "CREATE TABLE signin_links (n int)",
        "CREATE TABLE erased_families (family_id uuid)",
        "INSERT INTO sessions VALUES (1)",
        "INSERT INTO signin_links VALUES (1)",
        "INSERT INTO outbox VALUES (2, 'identity.signin_link_requested', now())",
    ],
    "school": [
        "CREATE TABLE families (id uuid, erased_at timestamptz)",
        "INSERT INTO families VALUES (gen_random_uuid(), NULL), (gen_random_uuid(), NULL)",
        f"INSERT INTO families VALUES ('{ERASED_BEFORE}', now())",
    ],
    "billing": ["CREATE TABLE erased_families (family_id uuid)"],
    "messages": ["CREATE TABLE erased_families (family_id uuid)"],
}


def url(name: str) -> str:
    return f"postgresql://{SERVER.username}:{SERVER.password}@{SERVER.hostname}:5432/{name}"


class Case(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.directory, True)
        self.config = backup.Config(self.directory, {k: url(f"bk_{k}") for k in backup.DATABASES})
        for name in self.databases():
            self.server(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        for key in backup.DATABASES:
            self.server(f'CREATE DATABASE "bk_{key}"')
            self.run_sql(key, "CREATE TABLE things (name text)")
            self.run_sql(key, f"INSERT INTO things VALUES ('first {key}')")
            self.run_sql(key, "CREATE TABLE outbox (n int, type text, published_at timestamptz)")
            self.run_sql(key, "INSERT INTO outbox VALUES (1, 'x.happened', now())")
            for statement in SCHEMA[key]:
                self.run_sql(key, statement)

    def server(self, statement):
        return backup.sql(self.config, "identity", statement, "postgres")

    def run_sql(self, key, statement):
        return backup.sql(self.config, key, statement)

    def things(self, key):
        return self.run_sql(key, "SELECT name FROM things ORDER BY name")

    def change_everything(self):
        for key in backup.DATABASES:
            self.run_sql(key, f"INSERT INTO things VALUES ('later {key}')")

    def databases(self):
        return self.server("SELECT datname FROM pg_database WHERE datname LIKE 'bk\\_%' ORDER BY 1")

    def finished(self):
        return [name for name, manifest in backup.backups(self.config) if manifest]

    def healthy(self, now=None):
        return backup.health(self.config, now or datetime.now(UTC))[0]


class RoundTrip(Case):
    def test_a_backup_holds_four_dumps_and_a_manifest(self):
        name = backup.make_backup(self.config)
        directory = self.directory / name
        self.assertEqual(
            sorted(p.name for p in directory.iterdir()),
            [
                "billing.dump",
                "identity.dump",
                "manifest.json",
                "messages.dump",
                "school.dump",
            ],
        )
        manifest = backup.verify(self.config, name)
        self.assertEqual(manifest["families"], 2)  # the erased one is not counted
        self.assertTrue(self.healthy())
        self.assertIn("families: 2", backup._describe(name, manifest))

    def test_restore_brings_back_all_four(self):
        name = backup.make_backup(self.config)
        self.change_everything()
        backup.restore_databases(self.config, name)
        for key in backup.DATABASES:
            self.assertEqual(self.things(key), [f"first {key}"])
            # Every event of the backup is published again.
            unpublished = "SELECT count(*) FROM outbox WHERE published_at IS NOT NULL"
            self.assertEqual(self.run_sql(key, unpublished), ["0"])
        # Nobody stays signed in; old links are gone and not sent again.
        for table in ("sessions", "signin_links"):
            self.assertEqual(self.run_sql("identity", f"SELECT count(*) FROM {table}"), ["0"])
        self.assertEqual(self.run_sql("identity", "SELECT type FROM outbox"), ["x.happened"])
        self.assertEqual(self.databases(), sorted(f"bk_{key}" for key in backup.DATABASES))


class RestoreRefusedOrUndone(Case):
    def setUp(self):
        super().setUp()
        self.name = backup.make_backup(self.config)
        self.change_everything()

    def assert_untouched(self):
        for key in backup.DATABASES:
            self.assertEqual(self.things(key), [f"first {key}", f"later {key}"])
        self.assertEqual(self.databases(), sorted(f"bk_{key}" for key in backup.DATABASES))

    def test_unknown_incomplete_and_damaged_backups_are_refused(self):
        path = self.directory / self.name / "billing.dump"
        content = path.read_bytes()
        cases = {
            "cut short": content[:-10],
            "changed": content[:-10] + bytes(10),
        }
        for what, damaged in cases.items():
            with self.subTest(what):
                path.write_bytes(damaged)
                with self.assertRaises(backup.BackupError):
                    backup.restore_databases(self.config, self.name)
        path.write_bytes(content)
        backup.verify(self.config, self.name)
        (self.directory / self.name / "manifest.json").unlink()
        for name in (self.name, "2020-01-01_00-00-00", "../x", ""):
            with self.subTest(name), self.assertRaises(backup.BackupError):
                backup.restore_databases(self.config, name)
        self.assert_untouched()

    def test_a_dump_that_cannot_be_read_is_refused_even_with_a_right_checksum(self):
        path = self.directory / self.name / "school.dump"
        path.write_bytes(path.read_bytes()[: path.stat().st_size // 2])
        manifest = self.directory / self.name / "manifest.json"
        data = json.loads(manifest.read_text())
        data["files"]["school.dump"] = {
            "size": path.stat().st_size,
            "sha256": backup._sha256(path),
        }
        manifest.write_text(json.dumps(data))
        with self.assertRaisesRegex(backup.BackupError, "cannot be read"):
            backup.verify(self.config, self.name)
        self.assert_untouched()

    def test_one_dump_fails_to_load(self):
        real = backup._load

        def load(config, key, dump):
            if key == "messages":
                raise backup.BackupError("no space left")
            real(config, key, dump)

        with mock.patch.object(backup, "_load", load):
            self.assertEqual(
                backup.main(["restore-databases", self.name], self.config), 3
            )
        self.assert_untouched()

    def test_a_swap_that_fails_is_swapped_back(self):
        real = backup._swap

        def swap(config, key):
            if key == "billing":
                raise backup.BackupError("busy")
            real(config, key)

        with mock.patch.object(backup, "_swap", swap):
            with self.assertRaises(backup.NothingChanged):
                backup.restore_databases(self.config, self.name)
        self.assert_untouched()

    def test_a_swap_that_cannot_be_undone_says_which_hold_the_backup(self):
        real = backup._swap

        def swap(config, key):
            if key == "billing":
                raise backup.BackupError("busy")
            real(config, key)

        with (
            mock.patch.object(backup, "_swap", swap),
            mock.patch.object(backup, "_swap_back", side_effect=backup.BackupError("gone")),
        ):
            self.assertEqual(backup.main(["restore-databases", self.name], self.config), 4)
        self.assertEqual(self.things("identity"), ["first identity"])
        self.assertIn("bk_identity_old", self.databases())

    def test_a_database_left_renamed_is_put_back(self):
        self.server('ALTER DATABASE "bk_school" RENAME TO "bk_school_old"')
        self.assertEqual(backup.recover(self.config), ["school"])
        self.assert_untouched()


class Unfinished(Case):
    def setUp(self):
        super().setUp()
        self.name = backup.make_backup(self.config)
        self.change_everything()
        self.marker = self.directory / backup.UNFINISHED

    def restore(self, saved=""):
        return backup.main(["restore-databases", self.name, "--saved", saved], self.config)

    def failing_at_billing(self, undone):
        real = backup._swap

        def swap(config, key):
            if key == "billing":
                raise backup.BackupError("busy")
            real(config, key)

        patches = {"_swap": swap}
        if not undone:
            patches["_swap_back"] = mock.Mock(side_effect=backup.BackupError("gone"))
        return mock.patch.multiple(backup, **patches)

    def test_recorded_before_the_swap_until_finished(self):
        real = backup._swap
        seen = []

        def swap(config, key):
            seen.append(self.marker.exists())
            real(config, key)

        with mock.patch.object(backup, "_swap", swap):
            self.assertEqual(self.restore("saved-before"), 0)
        self.assertEqual(seen, [True] * 4)
        self.assertEqual(self.marker.read_text(), "saved-before\n")
        self.assertEqual(backup.main(["restore-finished"], self.config), 0)
        self.assertFalse(self.marker.exists())

    def test_not_recorded_when_everything_was_undone(self):
        with mock.patch.object(backup, "_load", side_effect=backup.BackupError("full")):
            self.assertEqual(self.restore(), 3)
        self.assertFalse(self.marker.exists())
        with self.failing_at_billing(undone=True):
            self.assertEqual(self.restore(), 3)
        self.assertFalse(self.marker.exists())

    def test_half_way_stays_recorded_even_if_a_later_try_is_undone(self):
        with self.failing_at_billing(undone=False):
            self.assertEqual(self.restore("first"), 4)
        self.assertEqual(self.marker.read_text(), "first\n")
        with self.failing_at_billing(undone=True):
            self.assertEqual(self.restore("second"), 3)
        self.assertEqual(self.marker.read_text(), "first\n")

    def test_a_second_try_keeps_the_earlier_data(self):
        with self.failing_at_billing(undone=False):
            self.assertEqual(self.restore(), 4)
        self.assertEqual(self.restore(), 0)
        for key in ("identity", "school"):
            kept = [n for n in self.databases() if n.startswith(f"bk_{key}_old_")]
            self.assertEqual(len(kept), 1, self.databases())
            self.assertEqual(
                backup.sql(self.config, key, "SELECT name FROM things ORDER BY name", kept[0]),
                [f"first {key}", f"later {key}"],
            )
            self.assertEqual(self.things(key), [f"first {key}"])


class Failures(Case):
    def broken(self):
        urls = {**self.config.urls, "billing": url("bk_nowhere")}
        return backup.Config(self.directory, urls)

    def test_a_failed_dump_leaves_no_backup_and_shows(self):
        self.assertEqual(backup.main(["run"], self.broken()), 1)
        self.assertEqual(backup.backups(self.config), [])
        self.assertEqual(list(self.directory.glob("*.partial")), [])
        self.assertFalse(self.healthy())
        self.assertTrue(backup.due(self.config, datetime.now(UTC)))
        backup.make_backup(self.config)  # healthy again after a success
        self.assertTrue(self.healthy())

    def test_a_failure_after_a_good_backup_is_unhealthy_and_keeps_the_good_one(self):
        good = backup.make_backup(self.config)
        with self.assertRaisesRegex(backup.BackupError, "billing"):
            backup.make_backup(self.broken())
        self.assertEqual(self.finished(), [good])
        self.assertFalse(self.healthy())

    def test_a_directory_that_cannot_be_written(self):
        backup.make_backup(self.config)
        os.chmod(self.directory, 0o500)
        self.addCleanup(os.chmod, self.directory, 0o700)
        with self.assertRaises(backup.BackupError):
            backup.make_backup(self.config)
        ok, message = backup.health(self.config, datetime.now(UTC))
        self.assertFalse(ok)
        self.assertIn("cannot be written", message)

    def test_leftovers_of_a_killed_backup_are_removed(self):
        left = self.directory / "2026-01-01_01-30-00.partial"
        left.mkdir()
        (left / "school.dump").write_bytes(b"half")
        self.assertEqual(backup.backups(self.config), [])  # never looks good
        backup.make_backup(self.config)
        self.assertFalse(left.exists())


class Retention(Case):
    NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)

    def setUp(self):
        super().setUp()
        self.source = backup.make_backup(self.config, now=self.NOW)

    def aged(self, days, suffix="", kind="nightly"):
        made = self.NOW - timedelta(days=days)
        name = f"{made.astimezone(backup.PRAGUE):%Y-%m-%d_%H-%M-%S}{suffix}"
        shutil.copytree(self.directory / self.source, self.directory / name)
        path = self.directory / name / "manifest.json"
        data = json.loads(path.read_text())
        data.update(made_at=made.isoformat(), kind=kind)
        path.write_text(json.dumps(data))
        return name

    def test_thirty_days_and_older_go(self):
        young = self.aged(29)
        old = self.aged(30)
        older = self.aged(100, "-before-restore", "before-restore")
        self.assertEqual(sorted(backup.apply_retention(self.config, self.NOW)), [older, old])
        self.assertEqual(self.finished(), [young, self.source])

    def test_the_newest_good_one_stays_however_old(self):
        newest, older = self.aged(40), self.aged(50)
        shutil.rmtree(self.directory / self.source)
        damaged = self.aged_damaged(newest)
        self.assertEqual(sorted(backup.apply_retention(self.config, self.NOW)), [older, damaged])
        self.assertEqual(self.finished(), [newest])

    def aged_damaged(self, source):
        made = self.NOW - timedelta(days=35)
        name = f"{made.astimezone(backup.PRAGUE):%Y-%m-%d_%H-%M-%S}"
        shutil.copytree(self.directory / source, self.directory / name)
        path = self.directory / name / "manifest.json"
        data = json.loads(path.read_text())
        data["made_at"] = made.isoformat()
        path.write_text(json.dumps(data))
        dump = self.directory / name / "school.dump"
        dump.write_bytes(bytes(dump.stat().st_size))
        return name

    def test_a_before_restore_copy_does_not_push_out_the_newest_ordinary_one(self):
        ordinary = self.aged(40)
        copy = self.aged(1, "-before-restore", "before-restore")
        shutil.rmtree(self.directory / self.source)
        self.assertEqual(backup.apply_retention(self.config, self.NOW), [])
        self.assertEqual(self.finished(), [ordinary, copy])

    def test_saving_before_a_restore_removes_nothing(self):
        old = self.aged(40)
        saved = backup.make_backup(self.config, backup.BEFORE_RESTORE, now=self.NOW)
        self.assertTrue(saved.endswith("-before-restore"))
        self.assertIn(old, self.finished())
        backup.make_backup(self.config, now=self.NOW + timedelta(seconds=1))
        self.assertNotIn(old, self.finished())

    def test_old_ones_go_even_while_backups_fail(self):
        old = self.aged(40)
        urls = {**self.config.urls, "billing": url("bk_nowhere")}
        with self.assertRaises(backup.BackupError):
            backup.make_backup(backup.Config(self.directory, urls), now=self.NOW)
        self.assertEqual(self.finished(), [self.source])
        self.assertNotIn(old, self.finished())

    def test_unhealthy_when_the_newest_is_too_old(self):
        self.assertTrue(self.healthy(self.NOW + timedelta(hours=26)))
        self.assertFalse(self.healthy(self.NOW + timedelta(hours=26, minutes=1)))


class Schedule(Case):
    def at(self, day, hour, minute=0):
        return datetime(2026, 12, day, hour, minute, tzinfo=backup.PRAGUE)

    def test_the_last_time_it_was_due(self):
        at = day_time(1, 30)
        self.assertEqual(backup.last_scheduled(self.at(3, 1, 29), at), self.at(2, 1, 30))
        self.assertEqual(backup.last_scheduled(self.at(3, 1, 30), at), self.at(3, 1, 30))
        self.assertEqual(backup.last_scheduled(self.at(3, 23), at), self.at(3, 1, 30))

    def test_due_at_night_and_after_a_missed_night(self):
        self.assertTrue(backup.due(self.config, self.at(3, 12)))  # none yet
        backup.make_backup(self.config, now=self.at(3, 12))
        self.assertFalse(backup.due(self.config, self.at(4, 1, 29)))
        self.assertTrue(backup.due(self.config, self.at(4, 1, 30)))
        self.assertTrue(backup.due(self.config, self.at(9, 8)))


class Ledger(Case):
    def test_erased_families_are_added_and_never_removed(self):
        backup.make_backup(self.config)
        self.assertEqual([str(i) for i in backup.ledger(self.config)], [ERASED_BEFORE])
        for key in ("identity", "billing", "messages"):
            self.run_sql(key, f"INSERT INTO erased_families VALUES ('{ERASED_LATER}')")
        self.run_sql("school", "DELETE FROM families")
        self.assertEqual(backup.main(["erased-ids"], self.config), 0)
        self.assertEqual(
            sorted(str(i) for i in backup.ledger(self.config)),
            sorted([ERASED_BEFORE, ERASED_LATER]),
        )
        text = (self.directory / backup.LEDGER).read_text()
        self.assertEqual(len(text.splitlines()), 2)  # ids only, one per line

    def test_a_database_that_cannot_be_read_does_not_lose_the_others(self):
        urls = {**self.config.urls, "identity": url("bk_nowhere")}
        problems = backup.record_erased(backup.Config(self.directory, urls))
        self.assertEqual(len(problems), 1)
        self.assertEqual([str(i) for i in backup.ledger(self.config)], [ERASED_BEFORE])


if __name__ == "__main__":
    unittest.main()
