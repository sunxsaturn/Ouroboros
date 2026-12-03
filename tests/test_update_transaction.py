import importlib.util
import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "maintenance" / "config-deploy-transaction.py"
SPEC = importlib.util.spec_from_file_location("config_deploy_transaction", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ConfigDeployTransactionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name)
        self.config = self.home / ".config/hypr/hyprland.lua"
        self.config.parent.mkdir(parents=True)
        self.config.write_text("known-good configuration\n", encoding="utf-8")
        self.config.chmod(0o600)

    def tearDown(self):
        self.temp.cleanup()

    def records(self):
        directory = self.home / ".local/share/arch-hyprland-desktop/transactions"
        return list(directory.glob("*.json"))

    def test_dry_run_creates_no_transaction_or_snapshot(self):
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch.object(MODULE.subprocess, "run") as run:
                self.assertEqual(MODULE.execute_transaction(ROOT, apply=False), 0)
        run.assert_not_called()
        self.assertFalse((self.home / ".local/share/arch-hyprland-desktop").exists())

    def test_success_records_committed_transaction(self):
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch.object(
                MODULE.subprocess, "run",
                return_value=subprocess.CompletedProcess([], 0),
            ):
                self.assertEqual(MODULE.execute_transaction(ROOT, apply=True), 0)
        records = self.records()
        self.assertEqual(len(records), 1)
        record = json.loads(records[0].read_text(encoding="utf-8"))
        self.assertEqual(record["status"], "committed")
        self.assertEqual(record["scope"], "hyprland-user-config-deployment")
        self.assertIsNotNone(record["snapshot"])

    def test_failed_deployment_restores_pre_update_configuration(self):
        def failed_deploy(*args, **kwargs):
            self.config.write_text("partially deployed bad config\n", encoding="utf-8")
            return subprocess.CompletedProcess(args[0], 7)

        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch.object(MODULE.subprocess, "run", side_effect=failed_deploy):
                self.assertEqual(MODULE.execute_transaction(ROOT, apply=True), 7)
        self.assertEqual(self.config.read_text(encoding="utf-8"), "known-good configuration\n")
        record = json.loads(self.records()[0].read_text(encoding="utf-8"))
        self.assertEqual(record["status"], "rolled_back")
        self.assertEqual(record["deploy_exit_code"], 7)

    def test_failed_first_deployment_removes_only_exact_new_config(self):
        self.config.unlink()

        def failed_first_deploy(*args, **kwargs):
            source = ROOT / "config/hyprland/hyprland.lua"
            self.config.write_bytes(source.read_bytes())
            return subprocess.CompletedProcess(args[0], 9)

        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch.object(MODULE.subprocess, "run", side_effect=failed_first_deploy):
                self.assertEqual(MODULE.execute_transaction(ROOT, apply=True), 9)
        self.assertFalse(self.config.exists())
        record = json.loads(self.records()[0].read_text(encoding="utf-8"))
        self.assertEqual(record["status"], "rolled_back")
        self.assertIsNone(record["snapshot"])

    def test_deployment_process_launch_failure_is_recorded_without_rollback(self):
        original = self.config.read_bytes()
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch.object(
                MODULE.subprocess, "run", side_effect=FileNotFoundError("missing bash")
            ):
                self.assertEqual(MODULE.execute_transaction(ROOT, apply=True), 4)
        self.assertEqual(self.config.read_bytes(), original)
        record = json.loads(self.records()[0].read_text(encoding="utf-8"))
        self.assertEqual(record["status"], "not_started")
        self.assertEqual(record["launch_error"], "FileNotFoundError")
        self.assertNotIn("deploy_exit_code", record)

    def test_transaction_directory_is_private_even_when_preexisting(self):
        directory = self.home / ".local/share/arch-hyprland-desktop/transactions"
        directory.mkdir(parents=True)
        directory.chmod(0o755)
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            result = MODULE.transaction_directory(self.home)
        self.assertEqual(result, directory)
        self.assertEqual(stat.S_IMODE(directory.stat().st_mode), 0o700)


if __name__ == "__main__":
    unittest.main()
