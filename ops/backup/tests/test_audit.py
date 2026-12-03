"""Audit findings 15 and 24: what an unfinished restore stops, and scripts/restore.sh
run against a stand-in for docker."""

import os
import shutil
import subprocess
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import mock

import backup

from .test_backup import Case

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "restore.sh"


class UnfinishedStops(Case):
    def setUp(self):
        super().setUp()
        self.name = backup.make_backup(self.config)
        self.change_everything()
        self.marker = self.directory / backup.UNFINISHED

    def marked(self):
        query = (
            "SELECT datname FROM pg_database WHERE datname LIKE 'bk\\_%' "
            f"AND shobj_description(oid, 'pg_database') = '{backup.MARK}' ORDER BY 1"
        )
        return self.server(query)

    def live(self):
        return sorted(f"bk_{key}" for key in backup.DATABASES)

    def restore(self):
        return backup.main(["restore-databases", self.name], self.config)

    def test_finding_24_the_databases_are_marked_before_the_first_swap(self):
        real = backup._swap
        seen = []

        def swap(config, key):
            seen.append(len(self.marked()))
            real(config, key)

        with mock.patch.object(backup, "_swap", swap):
            self.assertEqual(self.restore(), 0)
        self.assertEqual(seen[0], 8)  # the live ones and those loaded beside them
        self.assertEqual(self.marked(), self.live())
        self.assertEqual(backup.main(["restore-finished"], self.config), 0)
        self.assertEqual(self.marked(), [])
        self.assertFalse(self.marker.exists())

    def test_finding_24_a_first_try_swapped_back_leaves_no_mark(self):
        real = backup._swap

        def swap(config, key):
            if key == "billing":
                raise backup.BackupError("busy")
            real(config, key)

        with mock.patch.object(backup, "_swap", swap):
            self.assertEqual(self.restore(), 3)
        self.assertEqual(self.marked(), [])
        self.assertFalse(self.marker.exists())

    def test_finding_24_a_later_try_that_is_undone_keeps_the_marks(self):
        self.assertEqual(self.restore(), 0)
        with mock.patch.object(backup, "_load", side_effect=backup.BackupError("full")):
            self.assertEqual(self.restore(), 3)
        self.assertEqual(self.marked(), self.live())

    def test_finding_24_no_backup_is_made_or_removed_meanwhile(self):
        self.marker.write_text("\n")
        later = datetime.now(UTC) + timedelta(days=40)
        for kind in ("manual", "nightly"):
            with self.assertRaisesRegex(backup.BackupError, "did not finish"):
                backup.make_backup(self.config, kind, later)
        self.assertEqual(self.finished(), [self.name])
        ok, message = backup.health(self.config, datetime.now(UTC))
        self.assertFalse(ok)
        self.assertIn("did not finish", message)
        saved = backup.make_backup(self.config, backup.BEFORE_RESTORE, later)
        self.assertEqual(self.finished(), [self.name, saved])


# Logs what it is asked; fails what FAKE_FAIL names.
DOCKER = """#!/usr/bin/env bash
echo "$*" >>"$FAKE_LOG"
case "$*" in
  *"run --before-restore"*) echo saved-before ;;
  *erase-listed*) cat >/dev/null ;;
esac
if [[ -n ${FAKE_FAIL:-} && "$*" == *"$FAKE_FAIL"* ]]; then exit 1; fi
exit 0
"""


class Script(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        (self.root / "scripts").mkdir()
        (self.root / "bin").mkdir()
        shutil.copy(SCRIPT, self.root / "scripts" / "restore.sh")
        docker = self.root / "bin" / "docker"
        docker.write_text(DOCKER)
        docker.chmod(0o755)
        self.log = self.root / "docker.log"
        self.lock = self.root / ".restore.lock"

    def run_script(self, *arguments, fail=""):
        env = {
            **os.environ,
            "PATH": f"{self.root / 'bin'}:{os.environ['PATH']}",
            "FAKE_LOG": str(self.log),
            "FAKE_FAIL": fail,
        }
        return subprocess.run(
            ["bash", str(self.root / "scripts" / "restore.sh"), *arguments],
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def asked(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def where(self, part):
        return next(i for i, line in enumerate(self.asked()) if part in line)

    def test_finding_15_reminders_are_held_before_the_restore_counts_as_finished(self):
        done = self.run_script("some-backup", "--yes")
        self.assertEqual(done.returncode, 0, done.stderr)
        hold = self.where("billing python -m app.cli hold-reminders")
        self.assertLess(self.where("restore-databases"), hold)
        self.assertLess(hold, self.where("backup restore-finished"))
        self.assertIn("ON HOLD", done.stdout)
        self.assertFalse(self.lock.exists())

    def test_finding_15_a_failed_hold_leaves_the_restore_unfinished(self):
        done = self.run_script("some-backup", "--yes", fail="hold-reminders")
        self.assertNotEqual(done.returncode, 0)
        self.assertNotIn("restore-finished", self.log.read_text())
        self.assertNotIn("up -d --wait\n", self.log.read_text().split("hold-reminders")[1])
        self.assertIn("left stopped", done.stderr)
        self.assertFalse(self.lock.exists())

    def held_by(self, pid):
        self.lock.mkdir()
        (self.lock / "pid").write_text(f"{pid}\n")

    def test_finding_24_a_second_restore_is_refused(self):
        self.held_by(os.getpid())
        done = self.run_script("some-backup", "--yes")
        self.assertEqual(done.returncode, 1)
        self.assertIn("Another restore is running", done.stderr)
        self.assertEqual(self.asked(), [])
        self.assertTrue(self.lock.exists())  # still the other one's
        # Listing the backups needs no lock.
        self.assertEqual(self.run_script().returncode, 0)

    def test_finding_24_the_lock_of_a_dead_process_is_taken_over(self):
        gone = subprocess.Popen(["true"])
        gone.wait()
        self.held_by(gone.pid)
        done = self.run_script("some-backup", "--yes")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(self.lock.exists())

    def test_finding_24_a_refused_backup_releases_the_lock(self):
        done = self.run_script("some-backup", "--yes", fail="verify")
        self.assertEqual(done.returncode, 1)
        self.assertFalse(self.lock.exists())
