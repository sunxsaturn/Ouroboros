import contextlib
import importlib.util
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from io import StringIO

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "maintenance" / "project-update-transaction.py"
SPEC = importlib.util.spec_from_file_location("project_update_transaction", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ProjectUpdateTransactionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def run_transaction(self, runner=None, inventory_capture=None):
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            return MODULE.execute_transaction(
                ROOT,
                apply=True,
                runner=runner,
                inventory_capture=inventory_capture,
            )

    def records(self):
        directory = self.home / MODULE.TRANSACTION_RELATIVE
        return list(directory.glob("project-*.json"))

    def test_dry_run_creates_no_journal_inventory_or_commands(self):
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch.object(MODULE.subprocess, "run") as run:
                with mock.patch.object(MODULE, "capture_prechange_inventory") as inventory:
                    result = MODULE.execute_transaction(ROOT, apply=False)
        self.assertEqual(result, 0)
        run.assert_not_called()
        inventory.assert_not_called()
        self.assertFalse((self.home / MODULE.TRANSACTION_RELATIVE).exists())
        self.assertFalse((self.home / ".local/share/arch-hyprland-desktop/inventories").exists())

    def test_dry_run_labels_mount_phase_as_data_volume_discovery(self):
        plan = [
            ("application_preflight", []),
            ("pre_change_package_inventory", []),
            ("sudo_authorization", []),
            ("base_system_upgrade", []),
            ("application_installation", []),
            ("wake_on_lan_configuration", []),
            ("allowlisted_mount_configuration", []),
            ("core_services_configuration", []),
            ("hyprland_config_deployment", []),
        ]
        output = StringIO()
        with mock.patch.object(MODULE, "command_plan", return_value=plan):
            with contextlib.redirect_stdout(output):
                MODULE.print_plan()
        self.assertIn("data_volume_mount_configuration", output.getvalue())
        self.assertNotIn("allowlisted_mount_configuration", output.getvalue())
        self.assertIn("data-volume mount changes", output.getvalue())

    def test_success_records_all_phases_privately_and_keeps_inventory_reference(self):
        def runner(*args, **kwargs):
            return SimpleNamespace(returncode=0)

        result = self.run_transaction(
            runner=runner,
            inventory_capture=lambda: {"record": "pacman-fixture.json", "package_count": 535},
        )
        self.assertEqual(result, 0)
        records = self.records()
        self.assertEqual(len(records), 1)
        record = json.loads(records[0].read_text(encoding="utf-8"))
        self.assertEqual(record["status"], "completed")
        self.assertEqual(record["package_inventory"], {"record": "pacman-fixture.json", "package_count": 535})
        self.assertEqual([step["name"] for step in record["steps"]], list(MODULE.STEP_NAMES))
        self.assertTrue(all(step["status"] == "completed" for step in record["steps"]))
        self.assertEqual(stat.S_IMODE(records[0].stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(records[0].parent.stat().st_mode), 0o700)

    def test_prechange_inventory_is_captured_before_any_system_change(self):
        events = []

        def inventory():
            events.append("inventory")
            return {"record": "pacman-before.json", "package_count": 2}

        def runner(command, **kwargs):
            joined = " ".join(command)
            label = next(
                (name for name in ("install_applications.py", "install-base.sh", "enable-wol.sh",
                                   "mount-data-disks.sh", "enable-core-services.sh",
                                   "config-deploy-transaction.py") if name in joined),
                command[0],
            )
            events.append(label)
            return SimpleNamespace(returncode=0)

        self.run_transaction(runner=runner, inventory_capture=inventory)
        self.assertEqual(events[0], "install_applications.py")
        self.assertEqual(events[1], "inventory")
        self.assertEqual(events[2], "sudo")
        self.assertLess(events.index("install-base.sh"), events.index("install_applications.py", 1))

    def test_hyprland_config_deployment_is_the_final_stage(self):
        commands = []

        def runner(command, **kwargs):
            commands.append(command)
            return SimpleNamespace(returncode=0)

        self.run_transaction(
            runner=runner,
            inventory_capture=lambda: {"record": "pacman-before.json", "package_count": 5},
        )
        self.assertEqual(Path(commands[-1][1]).name, "config-deploy-transaction.py")
        self.assertEqual(Path(commands[-2][2]).name, "enable-core-services.sh")

    def test_failed_base_upgrade_stops_later_stages_and_records_partial_state(self):
        commands = []

        def runner(command, **kwargs):
            commands.append(command)
            if "install-base.sh" in " ".join(command):
                return SimpleNamespace(returncode=8)
            return SimpleNamespace(returncode=0)

        result = self.run_transaction(
            runner=runner,
            inventory_capture=lambda: {"record": "pacman-before.json", "package_count": 5},
        )
        self.assertEqual(result, 8)
        self.assertFalse(any("install_applications.py" in " ".join(command) and "--apply" in command for command in commands))
        record = json.loads(self.records()[0].read_text(encoding="utf-8"))
        self.assertEqual(record["status"], "partial_failure")
        base = next(step for step in record["steps"] if step["name"] == "base_system_upgrade")
        self.assertEqual(base["status"], "failed")
        self.assertTrue(record["partial_changes_possible"])
        self.assertIn("Pacman system upgrades and package changes", record["rollback_policy"]["not_automatically_rolled_back"])

    def test_preflight_failure_stops_before_inventory_or_system_changes(self):
        calls = []

        def runner(command, **kwargs):
            calls.append(command)
            return SimpleNamespace(returncode=2)

        result = self.run_transaction(
            runner=runner,
            inventory_capture=lambda: self.fail("inventory must not run after failed preflight"),
        )
        self.assertEqual(result, 2)
        self.assertEqual(len(calls), 1)
        record = json.loads(self.records()[0].read_text(encoding="utf-8"))
        self.assertEqual(record["status"], "failed")
        self.assertFalse(record["partial_changes_possible"])
        self.assertEqual(record["steps"][0]["status"], "failed")
        self.assertEqual(record["steps"][1]["status"], "pending")

    def test_cli_rejects_profile_selection_before_journal_creation(self):
        env = {**os.environ, "HOME": str(self.home), "PYTHONDONTWRITEBYTECODE": "1"}
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--profile", "gaming"],
            env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, timeout=10, check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("unrecognized arguments: --profile", result.stderr)
        self.assertFalse((self.home / MODULE.TRANSACTION_RELATIVE).exists())

    def test_preexisting_transaction_directory_is_restricted_to_0700(self):
        directory = self.home / MODULE.TRANSACTION_RELATIVE
        directory.mkdir(parents=True)
        directory.chmod(0o755)
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            fd = MODULE.open_transaction_directory(self.home, create=True)
            os.close(fd)
        self.assertEqual(stat.S_IMODE(directory.stat().st_mode), 0o700)

    def test_interrupted_phase_remains_inspectable_and_status_is_read_only(self):
        def runner(command, **kwargs):
            if "install-base.sh" in " ".join(command):
                raise KeyboardInterrupt()
            return SimpleNamespace(returncode=0)

        with self.assertRaises(KeyboardInterrupt):
            self.run_transaction(
                runner=runner,
                inventory_capture=lambda: {"record": "pacman-before.json", "package_count": 5},
            )
        record_path = self.records()[0]
        before = record_path.read_bytes()
        output = StringIO()
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with contextlib.redirect_stdout(output):
                result = MODULE.show_status()
        self.assertEqual(result, 1)
        self.assertIn("in_progress", output.getvalue())
        self.assertIn("base_system_upgrade: running", output.getvalue())
        self.assertIn("read-only", output.getvalue())
        self.assertEqual(record_path.read_bytes(), before)


    def test_active_update_lock_blocks_second_writer_and_releases_on_close(self):
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            directory_fd = MODULE.open_transaction_directory(self.home, create=True)
            first_lock = MODULE.acquire_transaction_lock(directory_fd)
            try:
                with self.assertRaises(MODULE.BACKUP.SafetyError):
                    MODULE.acquire_transaction_lock(directory_fd)
            finally:
                os.close(first_lock)
            second_lock = MODULE.acquire_transaction_lock(directory_fd)
            os.close(second_lock)
            os.close(directory_fd)

        lock_path = self.home / MODULE.TRANSACTION_RELATIVE / MODULE.LOCK_FILENAME
        self.assertTrue(lock_path.is_file())
        self.assertEqual(stat.S_IMODE(lock_path.stat().st_mode), 0o600)

    def test_update_lock_refuses_symlink_without_touching_target(self):
        directory = self.home / MODULE.TRANSACTION_RELATIVE
        directory.mkdir(parents=True)
        directory.chmod(0o700)
        target = self.home / "lock-target"
        target.write_text("untouched", encoding="utf-8")
        (directory / MODULE.LOCK_FILENAME).symlink_to(target)
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            directory_fd = MODULE.open_transaction_directory(self.home, create=True)
            try:
                with self.assertRaises(MODULE.BACKUP.SafetyError):
                    MODULE.acquire_transaction_lock(directory_fd)
            finally:
                os.close(directory_fd)
        self.assertEqual(target.read_text(encoding="utf-8"), "untouched")

    def test_failed_final_config_deployment_is_recorded_as_partial_failure(self):
        commands = []

        def runner(command, **kwargs):
            commands.append(" ".join(command))
            if "config-deploy-transaction.py" in " ".join(command):
                return SimpleNamespace(returncode=4)
            return SimpleNamespace(returncode=0)

        result = self.run_transaction(
            runner=runner,
            inventory_capture=lambda: {"record": "pacman-before.json", "package_count": 535},
        )
        self.assertEqual(result, 4)
        self.assertTrue("config-deploy-transaction.py" in commands[-1])
        record = json.loads(self.records()[0].read_text(encoding="utf-8"))
        self.assertEqual(record["status"], "partial_failure")
        self.assertTrue(record["partial_changes_possible"])
        config_step = record["steps"][-1]
        self.assertEqual(config_step["name"], "hyprland_config_deployment")
        self.assertEqual(config_step["status"], "failed")
        self.assertTrue(all(step["status"] == "completed" for step in record["steps"][:-1]))
        self.assertIn(
            "The Hyprland Lua config is deployed last",
            record["rollback_policy"]["config_scope"],
        )


    def test_process_exit_mid_update_preserves_journal_and_releases_lock(self):
        bootstrap = r"""
import importlib.util, os, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location(
    "project_update_transaction", Path(sys.argv[1]) / "scripts/maintenance/project-update-transaction.py"
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
def terminate_on_upgrade(command, **kwargs):
    if "install-base.sh" in " ".join(command):
        os._exit(77)
    return type("Completed", (), {"returncode": 0})()
module.execute_transaction(
    Path(sys.argv[1]),
    apply=True,
    runner=terminate_on_upgrade,
    inventory_capture=lambda: {"record": "pacman-before.json", "package_count": 1},
)
"""
        env = {**os.environ, "HOME": str(self.home), "PYTHONDONTWRITEBYTECODE": "1"}
        crashed = subprocess.run(
            [sys.executable, "-c", bootstrap, str(ROOT)],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=10,
            check=False,
        )
        self.assertEqual(crashed.returncode, 77, crashed.stderr)
        records = self.records()
        self.assertEqual(len(records), 1)
        record_path = records[0]
        before = record_path.read_bytes()
        record = json.loads(before)
        self.assertEqual(record["status"], "in_progress")
        upgrade = next(step for step in record["steps"] if step["name"] == "base_system_upgrade")
        self.assertEqual(upgrade["status"], "running")

        status = subprocess.run(
            [sys.executable, str(SCRIPT), "--status"],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=10,
            check=False,
        )
        self.assertEqual(status.returncode, 1, status.stderr)
        self.assertIn("base_system_upgrade: running", status.stdout)
        self.assertEqual(record_path.read_bytes(), before)

        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            directory_fd = MODULE.open_transaction_directory(self.home, create=False)
            lock_fd = MODULE.acquire_transaction_lock(directory_fd)
            os.close(lock_fd)
            os.close(directory_fd)

    def test_status_cli_is_read_only_with_no_existing_records(self):
        env = {**os.environ, "HOME": str(self.home), "PYTHONDONTWRITEBYTECODE": "1"}
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--status"],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=10,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("No project-update transaction records", result.stdout)
        self.assertFalse((self.home / MODULE.TRANSACTION_RELATIVE).exists())

    def test_status_with_no_journal_is_read_only(self):
        output = StringIO()
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with contextlib.redirect_stdout(output):
                result = MODULE.show_status()
        self.assertEqual(result, 0)
        self.assertIn("No project-update transaction records", output.getvalue())
        self.assertFalse((self.home / MODULE.TRANSACTION_RELATIVE).exists())

    def test_status_rejects_symlinked_transaction_record(self):
        directory = self.home / MODULE.TRANSACTION_RELATIVE
        directory.mkdir(parents=True)
        directory.chmod(0o700)
        (directory / "project-20261130T000000.000000Z.json").symlink_to("/etc/passwd")
        output = StringIO()
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with contextlib.redirect_stdout(output):
                with self.assertRaises(MODULE.BACKUP.SafetyError):
                    MODULE.show_status()

    def test_status_rejects_duplicate_json_keys(self):
        directory = self.home / MODULE.TRANSACTION_RELATIVE
        directory.mkdir(parents=True)
        directory.chmod(0o700)
        path = directory / "project-20261130T000000.000000Z.json"
        path.write_text('{"format_version":1,"format_version":1}', encoding="utf-8")
        path.chmod(0o600)
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with self.assertRaises(MODULE.BACKUP.SafetyError):
                MODULE.show_status()


if __name__ == "__main__":
    unittest.main()
