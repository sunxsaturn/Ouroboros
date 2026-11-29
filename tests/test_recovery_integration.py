"""Subprocess integration drills for the real backup/recovery CLI.

Every scenario uses a disposable HOME. No live desktop configuration or
external storage is used.
"""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "scripts" / "maintenance" / "backup-recovery.py"
BACKUP_RELATIVE = Path(".local/share/arch-hyprland-desktop/backups")
PROTECTED = Path("/mnt/storage")


class RecoveryIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ahd-recovery-integration-")
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        if self.home == PROTECTED or PROTECTED in self.home.parents:
            self.fail("Integration HOME must never be inside /mnt/storage.")
        self.config = self.home / ".config/hypr/hyprland.lua"
        self.config.parent.mkdir(parents=True)
        self.original = b"-- known-good configuration\n"
        self.changed = b"-- simulated update configuration\n"
        self.config.write_bytes(self.original)
        self.config.chmod(0o600)

    def env(self):
        return {**os.environ, "HOME": str(self.home)}

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(TOOL), *map(str, args)],
            capture_output=True, text=True, env=self.env(),
            check=False, timeout=15,
        )

    def run_injected_cli(self, bootstrap, *args):
        return subprocess.run(
            [sys.executable, "-c", bootstrap, str(TOOL), *map(str, args)],
            capture_output=True, text=True, env=self.env(),
            check=False, timeout=15,
        )

    def create_snapshot(self):
        result = self.run_cli("create")
        self.assertEqual(result.returncode, 0, result.stderr)
        snapshots = list((self.home / BACKUP_RELATIVE).glob("snapshot-*"))
        self.assertEqual(len(snapshots), 1)
        return snapshots[0]

    def test_real_cli_snapshot_verify_plan_and_restore_lifecycle(self):
        snapshot = self.create_snapshot()
        verified = self.run_cli("verify", snapshot)
        self.assertEqual(verified.returncode, 0, verified.stderr)
        self.assertIn("PASS", verified.stdout)

        self.config.write_bytes(self.changed)
        planned = self.run_cli("restore", snapshot)
        self.assertEqual(planned.returncode, 0, planned.stderr)
        self.assertIn("PLAN ONLY", planned.stdout)
        self.assertEqual(self.config.read_bytes(), self.changed)

        restored = self.run_cli("restore", snapshot, "--apply")
        self.assertEqual(restored.returncode, 0, restored.stderr)
        self.assertEqual(self.config.read_bytes(), self.original)
        self.assertFalse((self.home / BACKUP_RELATIVE / "restore-pending.json").exists())

        safety_snapshots = list((self.home / BACKUP_RELATIVE).glob("snapshot-*"))
        self.assertEqual(len(safety_snapshots), 2)
        safety_payload = next(
            path for path in safety_snapshots if path != snapshot
        ) / "files/.config/hypr/hyprland.lua"
        self.assertEqual(safety_payload.read_bytes(), self.changed)

        status = self.run_cli("status")
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertIn("No pending restore transaction", status.stdout)

    def test_process_interruption_leaves_inspectable_pending_transaction(self):
        snapshot = self.create_snapshot()
        self.config.write_bytes(self.changed)
        bootstrap = r"""
import importlib.util, os, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("backup_recovery", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
original_sync = module.fsync_directory
destination_parent = Path.home() / ".config/hypr"
def interrupt_before_destination_directory_sync(path):
    if Path(path) == destination_parent:
        os._exit(77)
    return original_sync(path)
module.fsync_directory = interrupt_before_destination_directory_sync
sys.argv = [sys.argv[1], "restore", sys.argv[2], "--apply"]
raise SystemExit(module.main())
"""
        interrupted = self.run_injected_cli(bootstrap, snapshot)
        self.assertEqual(interrupted.returncode, 77, interrupted.stderr)
        self.assertEqual(self.config.read_bytes(), self.original)

        journal = self.home / BACKUP_RELATIVE / "restore-pending.json"
        self.assertTrue(journal.is_file())
        self.assertEqual(journal.stat().st_mode & 0o777, 0o600)
        journal_before = journal.read_bytes()

        status = self.run_cli("status")
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertIn("Pending restore journal: valid", status.stdout)
        self.assertIn("matches the intended restored snapshot", status.stdout)
        self.assertEqual(journal.read_bytes(), journal_before)
        self.assertEqual(self.config.read_bytes(), self.original)

        refused = self.run_cli("restore", snapshot, "--apply")
        self.assertEqual(refused.returncode, 4)
        self.assertIn("unfinished restore transaction", refused.stderr)
        self.assertEqual(self.config.read_bytes(), self.original)
        self.assertEqual(journal.read_bytes(), journal_before)

    def test_real_cli_rolls_back_after_destination_directory_sync_failure(self):
        snapshot = self.create_snapshot()
        self.config.write_bytes(self.changed)
        bootstrap = r"""
import importlib.util, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("backup_recovery", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
original_sync = module.fsync_directory
destination_parent = Path.home() / ".config/hypr"
failed = False
def fail_first_destination_sync(path):
    global failed
    if Path(path) == destination_parent and not failed:
        failed = True
        raise OSError("injected destination directory sync failure")
    return original_sync(path)
module.fsync_directory = fail_first_destination_sync
sys.argv = [sys.argv[1], "restore", sys.argv[2], "--apply"]
raise SystemExit(module.main())
"""
        result = self.run_injected_cli(bootstrap, snapshot)
        self.assertEqual(result.returncode, 4)
        self.assertIn("original configuration preserved", result.stderr)
        self.assertEqual(self.config.read_bytes(), self.changed)
        self.assertFalse((self.home / BACKUP_RELATIVE / "restore-pending.json").exists())

        status = self.run_cli("status")
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertIn("No pending restore transaction", status.stdout)


    def test_rollback_sync_failure_retains_journal_and_fails_closed(self):
        snapshot = self.create_snapshot()
        self.config.write_bytes(self.changed)
        bootstrap = r"""
import importlib.util, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("backup_recovery", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
original_sync = module.fsync_directory
destination_parent = Path.home() / ".config/hypr"
failures = 0
def fail_restore_and_rollback_sync(path):
    global failures
    if Path(path) == destination_parent:
        failures += 1
        if failures <= 2:
            raise OSError("injected restore/rollback directory sync failure")
    return original_sync(path)
module.fsync_directory = fail_restore_and_rollback_sync
sys.argv = [sys.argv[1], "restore", sys.argv[2], "--apply"]
raise SystemExit(module.main())
"""
        result = self.run_injected_cli(bootstrap, snapshot)
        self.assertEqual(result.returncode, 4)
        self.assertIn("rollback could not be confirmed", result.stderr)
        self.assertEqual(self.config.read_bytes(), self.changed)

        journal = self.home / BACKUP_RELATIVE / "restore-pending.json"
        self.assertTrue(journal.is_file(), "uncertain rollback must retain its journal")
        journal_before = journal.read_bytes()
        status = self.run_cli("status")
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertIn("Pending restore journal: valid", status.stdout)
        self.assertIn("matches the recorded pre-restore configuration", status.stdout)
        self.assertEqual(journal.read_bytes(), journal_before)
        self.assertEqual(self.config.read_bytes(), self.changed)

        refused = self.run_cli("restore", snapshot, "--apply")
        self.assertEqual(refused.returncode, 4)
        self.assertIn("unfinished restore transaction", refused.stderr)
        self.assertEqual(journal.read_bytes(), journal_before)
        self.assertEqual(self.config.read_bytes(), self.changed)

    def test_snapshot_publication_sync_failure_reports_unconfirmed_durability(self):
        bootstrap = r"""
import importlib.util, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("backup_recovery", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
original_sync = module.fsync_directory
backup_root = Path.home() / ".local/share/arch-hyprland-desktop/backups"
def fail_published_root_sync(path):
    if Path(path) == backup_root:
        raise OSError("injected published snapshot directory sync failure")
    return original_sync(path)
module.fsync_directory = fail_published_root_sync
sys.argv = [sys.argv[1], "create"]
raise SystemExit(module.main())
"""
        result = self.run_injected_cli(bootstrap)
        self.assertEqual(result.returncode, 4)
        self.assertIn("crash durability is unconfirmed", result.stderr)
        snapshots = list((self.home / BACKUP_RELATIVE).glob("snapshot-*"))
        self.assertEqual(len(snapshots), 1)
        verified = self.run_cli("verify", snapshots[0])
        self.assertEqual(verified.returncode, 0, verified.stderr)
        self.assertIn("PASS", verified.stdout)


    def test_failed_restore_of_previously_absent_config_removes_partial_file(self):
        snapshot = self.create_snapshot()
        self.config.unlink()
        bootstrap = r"""
import importlib.util, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("backup_recovery", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
original_sync = module.fsync_directory
destination_parent = Path.home() / ".config/hypr"
failed = False
def fail_first_destination_sync(path):
    global failed
    if Path(path) == destination_parent and not failed:
        failed = True
        raise OSError("injected destination directory sync failure")
    return original_sync(path)
module.fsync_directory = fail_first_destination_sync
sys.argv = [sys.argv[1], "restore", sys.argv[2], "--apply"]
raise SystemExit(module.main())
"""
        result = self.run_injected_cli(bootstrap, snapshot)
        self.assertEqual(result.returncode, 4)
        self.assertIn("original configuration preserved", result.stderr)
        self.assertFalse(self.config.exists(), "rollback must restore the original absence")
        self.assertFalse((self.home / BACKUP_RELATIVE / "restore-pending.json").exists())

        status = self.run_cli("status")
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertIn("No pending restore transaction", status.stdout)


    def test_journal_publication_sync_failure_retains_inspectable_journal(self):
        snapshot = self.create_snapshot()
        self.config.write_bytes(self.changed)
        bootstrap = r"""
import importlib.util, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("backup_recovery", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
original_sync = module.fsync_directory
backup_root = Path.home() / ".local/share/arch-hyprland-desktop/backups"
root_syncs = 0
def fail_journal_publication_sync(path):
    global root_syncs
    if Path(path) == backup_root:
        root_syncs += 1
        if root_syncs == 2:
            raise OSError("injected restore-journal publication sync failure")
    return original_sync(path)
module.fsync_directory = fail_journal_publication_sync
sys.argv = [sys.argv[1], "restore", sys.argv[2], "--apply"]
raise SystemExit(module.main())
"""
        result = self.run_injected_cli(bootstrap, snapshot)
        self.assertEqual(result.returncode, 4)
        self.assertIn("journal was published", result.stderr)
        self.assertIn("crash durability is unconfirmed", result.stderr)
        self.assertIn("original configuration was not replaced", result.stderr)
        self.assertEqual(self.config.read_bytes(), self.changed)

        journal = self.home / BACKUP_RELATIVE / "restore-pending.json"
        self.assertTrue(journal.is_file())
        self.assertEqual(journal.stat().st_mode & 0o777, 0o600)
        journal_before = journal.read_bytes()
        status = self.run_cli("status")
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertIn("Pending restore journal: valid", status.stdout)
        self.assertIn("matches the recorded pre-restore configuration", status.stdout)
        self.assertEqual(journal.read_bytes(), journal_before)
        self.assertEqual(self.config.read_bytes(), self.changed)

        refused = self.run_cli("restore", snapshot, "--apply")
        self.assertEqual(refused.returncode, 4)
        self.assertIn("unfinished restore transaction", refused.stderr)
        self.assertEqual(journal.read_bytes(), journal_before)


    def test_journal_cleanup_sync_failure_reports_unlink_durability_uncertainty(self):
        snapshot = self.create_snapshot()
        self.config.write_bytes(self.changed)
        bootstrap = r"""
import importlib.util, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("backup_recovery", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
original_sync = module.fsync_directory
backup_root = Path.home() / ".local/share/arch-hyprland-desktop/backups"
root_syncs = 0
def fail_journal_cleanup_sync(path):
    global root_syncs
    if Path(path) == backup_root:
        root_syncs += 1
        # 1: pre-restore safety snapshot publication
        # 2: pending-journal publication
        # 3: journal unlink after the destination has been synced
        if root_syncs == 3:
            raise OSError("injected restore-journal cleanup directory sync failure")
    return original_sync(path)
module.fsync_directory = fail_journal_cleanup_sync
sys.argv = [sys.argv[1], "restore", sys.argv[2], "--apply"]
raise SystemExit(module.main())
"""
        result = self.run_injected_cli(bootstrap, snapshot)
        self.assertEqual(result.returncode, 4)
        self.assertIn("Restore replacement and destination-directory sync completed", result.stderr)
        self.assertIn("journal was removed from the current filesystem namespace", result.stderr)
        self.assertIn("crash durability of the removal is unconfirmed", result.stderr)
        self.assertIn("journal may reappear after a crash", result.stderr)
        self.assertEqual(self.config.read_bytes(), self.original)

        journal = self.home / BACKUP_RELATIVE / "restore-pending.json"
        self.assertFalse(journal.exists(), "unlink is visible in the current namespace despite failed fsync")
        status = self.run_cli("status")
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertIn("No pending restore transaction", status.stdout)
        self.assertEqual(self.config.read_bytes(), self.original)


if __name__ == "__main__":
    unittest.main()
