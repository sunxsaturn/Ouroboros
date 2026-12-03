from pathlib import Path
import contextlib
import io
import importlib.util
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "scripts" / "maintenance" / "backup-recovery.py"


class RecoveryDrillTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.config = self.home / ".config/hypr/hyprland.lua"
        self.config.parent.mkdir(parents=True)
        self.config.write_text("original configuration\n", encoding="utf-8")

    def run_tool(self, *args):
        env = {**os.environ, "HOME": str(self.home)}
        return subprocess.run(
            [sys.executable, str(TOOL), *map(str, args)],
            capture_output=True, text=True, env=env, check=False, timeout=10,
        )

    def snapshot(self):
        backup_root = self.home / ".local/share/arch-hyprland-desktop/backups"
        existing = set(backup_root.glob("snapshot-*")) if backup_root.exists() else set()
        result = self.run_tool("create")
        self.assertEqual(result.returncode, 0, result.stderr)
        created = set(backup_root.glob("snapshot-*")) - existing
        self.assertEqual(len(created), 1, "snapshot creation must publish exactly one new snapshot")
        return created.pop()

    def manifest(self, snapshot):
        path = snapshot / "manifest.json"
        return path, json.loads(path.read_text(encoding="utf-8"))

    def test_source_parent_replaced_by_symlink_during_walk_is_rejected(self):
        module = self.load_module()
        outside = self.home / "attacker-controlled-directory"
        outside.mkdir()
        sentinel = outside / "hyprland.lua"
        sentinel.write_text("external content must not be copied\\n", encoding="utf-8")
        config_dir = self.home / ".config"
        original_open = os.open
        swapped = {"done": False}

        def swap_parent_before_open(path, flags, *args, **kwargs):
            if path == ".config" and kwargs.get("dir_fd") is not None and not swapped["done"]:
                config_dir.rename(self.home / ".config-original")
                config_dir.symlink_to(outside, target_is_directory=True)
                swapped["done"] = True
            return original_open(path, flags, *args, **kwargs)

        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch.object(module.os, "open", side_effect=swap_parent_before_open):
                with self.assertRaisesRegex(
                    module.SafetyError, "source path changed or became unsafe"
                ):
                    module.create_snapshot()

        self.assertTrue(swapped["done"], "parent-directory replacement did not occur")
        self.assertTrue(config_dir.is_symlink())
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "external content must not be copied\\n")
        backup_root = self.home / ".local/share/arch-hyprland-desktop/backups"
        self.assertFalse(list(backup_root.glob("snapshot-*")))
        self.assertFalse(list(backup_root.glob(".snapshot-*")))

    def test_source_replaced_by_symlink_before_snapshot_open_is_rejected(self):
        module = self.load_module()
        outside = self.home / "attacker-controlled-source"
        outside.write_text("must never be copied\\n", encoding="utf-8")
        real_open = os.open
        swapped = {"done": False}

        def swap_before_open(path, flags, *args, **kwargs):
            if path == self.config.name and kwargs.get("dir_fd") is not None and not swapped["done"]:
                self.config.unlink()
                self.config.symlink_to(outside)
                swapped["done"] = True
            return real_open(path, flags, *args, **kwargs)

        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch.object(module.os, "open", side_effect=swap_before_open):
                with self.assertRaisesRegex(
                    module.SafetyError, "source path changed or became unsafe"
                ):
                    module.create_snapshot()

        self.assertTrue(swapped["done"], "source replacement did not occur")
        self.assertTrue(self.config.is_symlink())
        backup_root = self.home / ".local/share/arch-hyprland-desktop/backups"
        self.assertFalse(list(backup_root.glob("snapshot-*")))
        self.assertFalse(list(backup_root.glob(".snapshot-*")))

    def test_snapshot_creation_fsyncs_payload_manifest_and_directories(self):
        module = self.load_module()
        file_syncs = []
        directory_syncs = []
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch.object(
                module, "fsync_file",
                side_effect=lambda path: file_syncs.append(Path(path)),
            ):
                with mock.patch.object(
                    module, "fsync_directory",
                    side_effect=lambda path: directory_syncs.append(Path(path)),
                ):
                    snapshot = module.create_snapshot()
        self.assertTrue(snapshot.is_dir())
        self.assertTrue(any(path.name == "hyprland.lua" and path.parts[-4:] == ("files", ".config", "hypr", "hyprland.lua") for path in file_syncs))
        self.assertTrue(any(path.name == "manifest.json" for path in file_syncs))
        self.assertTrue(any(path.parts[-3:] == ("files", ".config", "hypr") for path in directory_syncs))
        self.assertTrue(any(path.name.startswith(".snapshot-") for path in directory_syncs))
        self.assertIn(snapshot.parent, directory_syncs)

    def test_parent_fsync_failure_reports_published_snapshot_as_unconfirmed(self):
        module = self.load_module()
        backup_root = self.home / ".local/share/arch-hyprland-desktop/backups"
        real_sync = module.fsync_directory

        def fail_backup_root_sync(path):
            if Path(path) == backup_root:
                raise OSError("simulated backup-root sync failure")
            return real_sync(path)

        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch.object(module, "fsync_directory", side_effect=fail_backup_root_sync):
                with self.assertRaisesRegex(module.SafetyError, "durability is unconfirmed"):
                    module.create_snapshot()
        snapshots = list(backup_root.glob("snapshot-*"))
        self.assertEqual(len(snapshots), 1)
        manifest, files = module.load_and_verify(snapshots[0], self.home)
        self.assertEqual(len(files), 1)

    def test_snapshot_is_not_published_when_payload_fsync_fails(self):
        module = self.load_module()
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch.object(
                module, "fsync_file", side_effect=OSError("simulated storage failure")
            ):
                with self.assertRaisesRegex(OSError, "simulated storage failure"):
                    module.create_snapshot()
        backup_root = self.home / ".local/share/arch-hyprland-desktop/backups"
        self.assertFalse(list(backup_root.glob("snapshot-*")))
        self.assertFalse(list(backup_root.glob(".snapshot-*")))

    def test_malformed_manifest_is_rejected(self):
        snapshot = self.snapshot()
        (snapshot / "manifest.json").write_text("{not-json", encoding="utf-8")
        result = self.run_tool("verify", snapshot)
        self.assertEqual(result.returncode, 4)
        self.assertIn("Cannot read snapshot manifest", result.stderr)

    def test_manifest_replaced_by_symlink_during_open_is_rejected(self):
        snapshot = self.snapshot()
        manifest_path = snapshot / "manifest.json"
        outside = self.home / "attacker-controlled-manifest"
        outside.write_text(manifest_path.read_text(encoding="utf-8"), encoding="utf-8")
        module = self.load_module()
        real_open = os.open
        swapped = {"done": False}

        def swap_before_open(path, flags, *args, **kwargs):
            if Path(path) == manifest_path and not swapped["done"]:
                manifest_path.unlink()
                manifest_path.symlink_to(outside)
                swapped["done"] = True
            return real_open(path, flags, *args, **kwargs)

        with mock.patch.object(module.os, "open", side_effect=swap_before_open):
            with self.assertRaisesRegex(module.SafetyError, "Cannot read snapshot manifest"):
                module.load_and_verify(snapshot, self.home)
        self.assertTrue(swapped["done"], "manifest replacement did not occur")
        self.assertTrue(manifest_path.is_symlink())

    def test_duplicate_json_manifest_keys_are_rejected(self):
        snapshot = self.snapshot()
        path = snapshot / "manifest.json"
        raw = path.read_text(encoding="utf-8")
        path.write_text(raw.replace('"scope":', '"scope": "tampered", "scope":', 1), encoding="utf-8")
        result = self.run_tool("verify", snapshot)
        self.assertEqual(result.returncode, 4)
        self.assertIn("duplicate JSON keys", result.stderr)

    def test_duplicate_manifest_entries_are_rejected(self):
        snapshot = self.snapshot()
        path, manifest = self.manifest(snapshot)
        manifest["files"].append(dict(manifest["files"][0]))
        path.write_text(json.dumps(manifest), encoding="utf-8")
        result = self.run_tool("verify", snapshot)
        self.assertEqual(result.returncode, 4)
        self.assertIn("duplicate path", result.stderr)

    def test_manifest_schema_tampering_is_rejected(self):
        snapshot = self.snapshot()
        path, manifest = self.manifest(snapshot)
        manifest["scope"] = "whole-system"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        result = self.run_tool("verify", snapshot)
        self.assertEqual(result.returncode, 4)
        self.assertIn("invalid scope", result.stderr)

    def test_numeric_manifest_metadata_must_use_integer_types(self):
        snapshot = self.snapshot()
        path, manifest = self.manifest(snapshot)
        manifest["format_version"] = 1.0
        path.write_text(json.dumps(manifest), encoding="utf-8")
        result = self.run_tool("verify", snapshot)
        self.assertEqual(result.returncode, 4)
        self.assertIn("Unsupported snapshot format version", result.stderr)

        snapshot = self.snapshot()
        path, manifest = self.manifest(snapshot)
        manifest["files"][0]["mode"] = float(manifest["files"][0]["mode"])
        path.write_text(json.dumps(manifest), encoding="utf-8")
        result = self.run_tool("verify", snapshot)
        self.assertEqual(result.returncode, 4)
        self.assertIn("Unsafe or invalid file mode", result.stderr)

    def test_missing_payload_is_rejected(self):
        snapshot = self.snapshot()
        (snapshot / "files/.config/hypr/hyprland.lua").unlink()
        result = self.run_tool("verify", snapshot)
        self.assertEqual(result.returncode, 4)
        self.assertIn("missing or unsafe", result.stderr)

    def test_truncated_or_corrupted_payload_is_rejected(self):
        snapshot = self.snapshot()
        payload = snapshot / "files/.config/hypr/hyprland.lua"
        payload.write_bytes(b"partial")
        result = self.run_tool("verify", snapshot)
        self.assertEqual(result.returncode, 4)
        self.assertIn("Checksum mismatch", result.stderr)

    def test_path_traversal_and_unexpected_paths_are_rejected(self):
        snapshot = self.snapshot()
        path, manifest = self.manifest(snapshot)
        manifest["files"][0]["path"] = "../outside"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        result = self.run_tool("verify", snapshot)
        self.assertEqual(result.returncode, 4)
        self.assertIn("unknown or duplicate path", result.stderr)

    def test_payload_replaced_by_symlink_during_verification_is_rejected(self):
        snapshot = self.snapshot()
        payload = snapshot / "files/.config/hypr/hyprland.lua"
        outside = self.home / "attacker-controlled-payload"
        outside.write_text("external payload must not be read\\n", encoding="utf-8")
        module = self.load_module()
        real_open = os.open
        swapped = {"done": False}

        def swap_before_payload_open(path, flags, *args, **kwargs):
            if Path(path) == payload and not swapped["done"]:
                payload.unlink()
                payload.symlink_to(outside)
                swapped["done"] = True
            return real_open(path, flags, *args, **kwargs)

        with mock.patch.object(module.os, "open", side_effect=swap_before_payload_open):
            with self.assertRaisesRegex(module.SafetyError, "Snapshot file is missing or unsafe"):
                module.load_and_verify(snapshot, self.home)

        self.assertTrue(swapped["done"], "payload replacement did not occur")
        self.assertTrue(payload.is_symlink())

    def test_symlink_payload_is_rejected(self):
        snapshot = self.snapshot()
        payload = snapshot / "files/.config/hypr/hyprland.lua"
        real = payload.with_name("real-payload")
        payload.rename(real)
        payload.symlink_to(real)
        result = self.run_tool("verify", snapshot)
        self.assertEqual(result.returncode, 4)
        self.assertIn("symlink", result.stderr.lower())

    def test_fifo_payload_is_rejected_without_opening_it(self):
        snapshot = self.snapshot()
        payload = snapshot / "files/.config/hypr/hyprland.lua"
        payload.unlink()
        os.mkfifo(payload)
        result = self.run_tool("verify", snapshot)
        self.assertEqual(result.returncode, 4)
        self.assertIn("regular file", result.stderr)

    def test_simulated_failed_configuration_update_rolls_back(self):
        known_good = self.snapshot()
        self.config.write_text("simulated broken update\n", encoding="utf-8")
        result = self.run_tool("restore", known_good, "--apply")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.config.read_text(encoding="utf-8"), "original configuration\n")

    def test_restore_rejects_payload_replaced_by_symlink_after_verification(self):
        snapshot = self.snapshot()
        payload = snapshot / "files/.config/hypr/hyprland.lua"
        outside = self.home / "attacker-controlled-payload"
        outside.write_text("unverified replacement\\n", encoding="utf-8")
        module = self.load_module()
        original_load = module.load_and_verify
        swapped = {"done": False}

        def verify_then_swap(path, home):
            result = original_load(path, home)
            if Path(path) == snapshot and not swapped["done"]:
                payload.unlink()
                payload.symlink_to(outside)
                swapped["done"] = True
            return result

        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch.object(module, "load_and_verify", side_effect=verify_then_swap):
                with self.assertRaisesRegex(
                    module.SafetyError, "original configuration preserved"
                ) as raised:
                    module.restore_snapshot(snapshot, apply=True)
        self.assertIsInstance(raised.exception.__cause__, module.SafetyError)
        self.assertRegex(str(raised.exception.__cause__), "changed or became unsafe")
        self.assertTrue(swapped["done"], "payload replacement did not occur")
        self.assertEqual(self.config.read_text(encoding="utf-8"), "original configuration\n")

    def test_snapshot_artifacts_are_private_even_for_readable_source(self):
        self.config.chmod(0o644)
        snapshot = self.snapshot()
        backup_root = snapshot.parent
        files_dir = snapshot / "files"
        config_dir = files_dir / ".config"
        hypr_dir = config_dir / "hypr"
        payload = hypr_dir / "hyprland.lua"
        manifest = snapshot / "manifest.json"

        self.assertEqual(stat.S_IMODE(backup_root.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(snapshot.stat().st_mode), 0o700)
        for directory in (files_dir, config_dir, hypr_dir):
            with self.subTest(directory=directory.relative_to(snapshot)):
                self.assertEqual(stat.S_IMODE(directory.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(payload.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(manifest.stat().st_mode), 0o600)

    def load_module(self):
        spec = importlib.util.spec_from_file_location("backup_recovery_under_test", TOOL)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_failed_atomic_write_preserves_original_configuration(self):
        snapshot = self.snapshot()
        self.config.write_text("must remain intact\n", encoding="utf-8")
        module = self.load_module()
        real_replace = os.replace

        def fail_restore_replace(source, destination):
            if Path(source).name.startswith(".restore-") and not Path(source).name.startswith(".restore-journal-"):
                raise OSError("simulated interrupted write")
            return real_replace(source, destination)

        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch("os.replace", side_effect=fail_restore_replace):
                with self.assertRaisesRegex(module.SafetyError, "original configuration preserved"):
                    module.restore_snapshot(snapshot, apply=True)
        self.assertEqual(self.config.read_text(encoding="utf-8"), "must remain intact\n")

    def test_restore_metadata_is_fsynced_after_chmod_before_replace(self):
        snapshot = self.snapshot()
        module = self.load_module()
        real_sync = module.fsync_file
        synced = []

        def record_sync(path):
            synced.append(Path(path).name)
            return real_sync(path)

        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch.object(module, "fsync_file", side_effect=record_sync):
                self.assertEqual(module.restore_snapshot(snapshot, apply=True), 0)
        self.assertTrue(any(name.startswith(".restore-") and not name.startswith(".restore-journal-") for name in synced))
        self.assertEqual(self.config.read_text(encoding="utf-8"), "original configuration\n")

    def test_restore_metadata_fsync_failure_preserves_original_configuration(self):
        snapshot = self.snapshot()
        original = b"must survive metadata durability failure\n"
        self.config.write_bytes(original)
        module = self.load_module()
        real_fsync_file = module.fsync_file

        def fail_staged_sync(path):
            if Path(path).name.startswith(".restore-") and not Path(path).name.startswith(".restore-journal-"):
                raise OSError("simulated post-chmod metadata fsync failure")
            return real_fsync_file(path)

        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch.object(module, "fsync_file", side_effect=fail_staged_sync):
                with self.assertRaisesRegex(module.SafetyError, "original configuration preserved"):
                    module.restore_snapshot(snapshot, apply=True)
        self.assertEqual(self.config.read_bytes(), original)

    def test_directory_sync_failure_rolls_back_replaced_configuration(self):
        snapshot = self.snapshot()
        self.config.write_text("must be restored after failed commit\\n", encoding="utf-8")
        module = self.load_module()
        real_fsync = os.fsync
        real_fsync_file = module.fsync_file
        synced_files = []
        destination_dir = self.config.parent.stat()
        failed = {"value": False}

        def fail_restore_directory_sync(fd):
            descriptor_stat = os.fstat(fd)
            is_destination_dir = (
                stat.S_ISDIR(descriptor_stat.st_mode)
                and descriptor_stat.st_dev == destination_dir.st_dev
                and descriptor_stat.st_ino == destination_dir.st_ino
            )
            if is_destination_dir and not failed["value"]:
                failed["value"] = True
                raise OSError("simulated restore directory sync interruption")
            return real_fsync(fd)

        def record_fsync_file(path):
            synced_files.append(Path(path).name)
            return real_fsync_file(path)

        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch("os.fsync", side_effect=fail_restore_directory_sync):
                with mock.patch.object(module, "fsync_file", side_effect=record_fsync_file):
                    with self.assertRaisesRegex(module.SafetyError, "original configuration preserved"):
                        module.restore_snapshot(snapshot, apply=True)
        self.assertTrue(failed["value"], "fault injection did not reach restore commit")
        self.assertTrue(any(name.startswith(".rollback-") for name in synced_files))
        self.assertEqual(
            self.config.read_text(encoding="utf-8"),
            "must be restored after failed commit\\n",
        )




    def test_restore_journal_is_durable_before_destination_replace(self):
        snapshot = self.snapshot()
        module = self.load_module()
        events = []
        real_replace, real_fsync = os.replace, os.fsync
        root = self.home / ".local/share/arch-hyprland-desktop/backups"
        def observe_replace(source, destination):
            name = Path(source).name
            if name.startswith(".restore-") and not name.startswith(".restore-journal-"):
                journal = module.restore_journal_path(self.home)
                self.assertTrue(journal.is_file())
                self.assertEqual(json.loads(journal.read_text())["state"], "prepared")
                events.append("replace")
            return real_replace(source, destination)
        def observe_fsync(fd):
            info = os.fstat(fd)
            if (stat.S_ISDIR(info.st_mode) and info.st_ino == root.stat().st_ino
                    and module.restore_journal_path(self.home).exists()):
                events.append("journal-dir-fsync")
            return real_fsync(fd)
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch("os.replace", side_effect=observe_replace):
                with mock.patch("os.fsync", side_effect=observe_fsync):
                    self.assertEqual(module.restore_snapshot(snapshot, apply=True), 0)
        self.assertLess(events.index("journal-dir-fsync"), events.index("replace"))
        self.assertFalse(module.restore_journal_path(self.home).exists())

    def test_restore_journal_fsync_failure_prevents_destination_replace(self):
        snapshot = self.snapshot()
        original = b"must remain before publication\\n"
        self.config.write_bytes(original)
        module = self.load_module()
        real_fsync = os.fsync
        root = self.home / ".local/share/arch-hyprland-desktop/backups"
        def fail_root_sync(fd):
            info = os.fstat(fd)
            if stat.S_ISDIR(info.st_mode) and info.st_ino == root.stat().st_ino:
                raise OSError("simulated journal directory fsync failure")
            return real_fsync(fd)
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch("os.fsync", side_effect=fail_root_sync):
                with self.assertRaises(module.SafetyError):
                    module.restore_snapshot(snapshot, apply=True)
        self.assertEqual(self.config.read_bytes(), original)

    def test_interrupted_after_replace_leaves_pending_journal(self):
        snapshot = self.snapshot()
        self.config.write_text("changed before interrupted restore\n", encoding="utf-8")
        module = self.load_module()
        real_replace = os.replace
        class SimulatedProcessInterruption(BaseException):
            pass
        def interrupt_after_publish(source, destination):
            result = real_replace(source, destination)
            name = Path(source).name
            if name.startswith(".restore-") and not name.startswith(".restore-journal-"):
                raise SimulatedProcessInterruption()
            return result
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch("os.replace", side_effect=interrupt_after_publish):
                with self.assertRaises(SimulatedProcessInterruption):
                    module.restore_snapshot(snapshot, apply=True)
        journal = module.restore_journal_path(self.home)
        self.assertTrue(journal.is_file())
        self.assertEqual(json.loads(journal.read_text())["state"], "prepared")
        self.assertEqual(self.config.read_text(), "original configuration\n")

    def test_new_restore_refuses_to_overwrite_interrupted_transaction(self):
        snapshot = self.snapshot()
        module = self.load_module()
        journal = module.restore_journal_path(self.home)
        journal.parent.mkdir(parents=True, exist_ok=True)
        journal.write_text(json.dumps({"state": "prepared"}))
        original = self.config.read_bytes()
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with self.assertRaisesRegex(module.SafetyError, "unfinished restore transaction"):
                module.restore_snapshot(snapshot, apply=True)
        self.assertEqual(self.config.read_bytes(), original)
        self.assertTrue(journal.exists())

    def test_successful_restore_clears_journal_after_destination_directory_sync(self):
        snapshot = self.snapshot()
        module = self.load_module()
        events = []
        real_sync, real_clear = module.fsync_directory, module.clear_restore_journal
        def record_sync(path):
            if Path(path) == self.config.parent:
                events.append("destination-sync")
            return real_sync(path)
        def record_clear(home):
            events.append("journal-clear")
            return real_clear(home)
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch.object(module, "fsync_directory", side_effect=record_sync):
                with mock.patch.object(module, "clear_restore_journal", side_effect=record_clear):
                    self.assertEqual(module.restore_snapshot(snapshot, apply=True), 0)
        self.assertLess(events.index("destination-sync"), events.index("journal-clear"))
        self.assertFalse(module.restore_journal_path(self.home).exists())

    def test_rollback_failure_retains_pending_restore_journal(self):
        snapshot = self.snapshot()
        self.config.write_text("pre-restore configuration\\n")
        module = self.load_module()
        real_sync = module.fsync_directory
        attempts = {"destination": 0}
        def fail_both_destination_syncs(path):
            if Path(path) == self.config.parent:
                attempts["destination"] += 1
                if attempts["destination"] >= 1:
                    raise OSError("simulated destination/rollback directory sync failure")
            return real_sync(path)
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch.object(module, "fsync_directory", side_effect=fail_both_destination_syncs):
                with self.assertRaisesRegex(module.SafetyError, "rollback could not be confirmed"):
                    module.restore_snapshot(snapshot, apply=True)
        self.assertTrue(module.restore_journal_path(self.home).exists())

    def test_pending_journal_is_private(self):
        snapshot = self.snapshot()
        module = self.load_module()
        real_replace = os.replace
        def inspect_journal(source, destination):
            name = Path(source).name
            if name.startswith(".restore-") and not name.startswith(".restore-journal-"):
                journal = module.restore_journal_path(self.home)
                self.assertEqual(stat.S_IMODE(journal.stat().st_mode), 0o600)
                self.assertEqual(stat.S_IMODE(journal.parent.stat().st_mode), 0o700)
            return real_replace(source, destination)
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch("os.replace", side_effect=inspect_journal):
                self.assertEqual(module.restore_snapshot(snapshot, apply=True), 0)


    def test_status_reports_no_pending_restore_without_writing(self):
        module = self.load_module()
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(module.inspect_restore_journal(self.home), 0)
        self.assertIn("No pending restore transaction", output.getvalue())
        self.assertFalse(module.backup_root(self.home).exists())

    def test_status_does_not_miss_journal_when_parent_becomes_symlink(self):
        module = self.load_module()
        outside = self.home / "external-backup-directory"
        outside.mkdir()
        local_dir = self.home / ".local"
        real_open = os.open
        swapped = {"done": False}

        def insert_symlink_before_parent_open(path, flags, *args, **kwargs):
            if path == ".local" and kwargs.get("dir_fd") is not None and not swapped["done"]:
                local_dir.symlink_to(outside, target_is_directory=True)
                swapped["done"] = True
            return real_open(path, flags, *args, **kwargs)

        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch.object(module.os, "open", side_effect=insert_symlink_before_parent_open):
                with self.assertRaisesRegex(module.SafetyError, "path changed or became unsafe"):
                    module.inspect_restore_journal(self.home)
        self.assertTrue(swapped["done"], "backup-parent replacement did not occur")
        self.assertTrue(local_dir.is_symlink())

    def test_status_classifies_pending_restore_read_only(self):
        original_bytes = self.config.read_bytes()
        self.config.write_text("intended snapshot configuration\\n", encoding="utf-8")
        snapshot = self.snapshot()
        self.config.write_bytes(original_bytes)
        module = self.load_module()
        saved = snapshot / "files/.config/hypr/hyprland.lua"
        record = {
            "format_version": 1, "state": "prepared",
            "path": ".config/hypr/hyprland.lua",
            "snapshot": str(snapshot.relative_to(self.home)),
            "intended_sha256": module.sha256_file(saved),
            "original_exists": True,
            "original_sha256": module.sha256_file(self.config),
            "original_mode": stat.S_IMODE(self.config.stat().st_mode),
        }
        journal = module.restore_journal_path(self.home)
        journal.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        journal.write_text(json.dumps(record), encoding="utf-8")
        journal.chmod(0o600)
        before = self.config.read_bytes()
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(module.inspect_restore_journal(self.home), 0)
        self.assertIn("matches the recorded pre-restore configuration", output.getvalue())
        self.assertEqual(self.config.read_bytes(), before)
        self.assertTrue(journal.is_file())

    def test_status_rejects_duplicate_journal_keys(self):
        module = self.load_module()
        journal = module.restore_journal_path(self.home)
        journal.parent.mkdir(parents=True, exist_ok=True)
        journal.write_text('{"state":"prepared","state":"prepared"}', encoding="utf-8")
        journal.chmod(0o600)
        with self.assertRaisesRegex(module.SafetyError, "invalid"):
            module.inspect_restore_journal(self.home)

    def test_status_rejects_non_regular_fifo_journal_without_blocking(self):
        module = self.load_module()
        journal = module.restore_journal_path(self.home)
        journal.parent.mkdir(parents=True, exist_ok=True)
        os.mkfifo(journal, 0o600)
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with self.assertRaisesRegex(module.SafetyError, "regular file"):
                module.inspect_restore_journal(self.home)

    def test_status_rejects_oversized_journal_before_parsing(self):
        module = self.load_module()
        journal = module.restore_journal_path(self.home)
        journal.parent.mkdir(parents=True, exist_ok=True)
        journal.write_bytes(b" " * (module.MAX_MANIFEST_BYTES + 1))
        journal.chmod(0o600)
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with self.assertRaisesRegex(module.SafetyError, "1 MiB safety limit"):
                module.inspect_restore_journal(self.home)

    def test_status_rejects_journal_with_non_private_permissions(self):
        module = self.load_module()
        journal = module.restore_journal_path(self.home)
        journal.parent.mkdir(parents=True, exist_ok=True)
        journal.write_text("{}", encoding="utf-8")
        journal.chmod(0o640)
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with self.assertRaisesRegex(module.SafetyError, "mode 0600"):
                module.inspect_restore_journal(self.home)

    def prepare_status_journal(self, module):
        original_bytes = self.config.read_bytes()
        self.config.write_text("intended snapshot configuration\\n", encoding="utf-8")
        snapshot = self.snapshot()
        self.config.write_bytes(original_bytes)
        saved = snapshot / "files/.config/hypr/hyprland.lua"
        record = {
            "format_version": 1, "state": "prepared",
            "path": ".config/hypr/hyprland.lua",
            "snapshot": str(snapshot.relative_to(self.home)),
            "intended_sha256": module.sha256_file(saved),
            "original_exists": True,
            "original_sha256": module.sha256_file(self.config),
            "original_mode": stat.S_IMODE(self.config.stat().st_mode),
        }
        journal = module.restore_journal_path(self.home)
        journal.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        journal.write_text(json.dumps(record), encoding="utf-8")
        journal.chmod(0o600)
        return journal

    def test_status_rejects_config_parent_replaced_by_symlink_during_hash(self):
        module = self.load_module()
        self.prepare_status_journal(module)
        config_dir = self.config.parent
        outside = self.home / "external-config-directory"
        outside.mkdir()
        sentinel = outside / "hyprland.lua"
        sentinel.write_text("external config sentinel must not be read", encoding="utf-8")
        real_open = os.open
        swapped = {"done": False}

        def swap_config_parent(path, flags, *args, **kwargs):
            if path == "hypr" and kwargs.get("dir_fd") is not None and not swapped["done"]:
                config_dir.rename(self.home / "hypr-original")
                config_dir.symlink_to(outside, target_is_directory=True)
                swapped["done"] = True
            return real_open(path, flags, *args, **kwargs)

        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch.object(module.os, "open", side_effect=swap_config_parent):
                with self.assertRaisesRegex(module.SafetyError, "changed or became unsafe"):
                    module.inspect_restore_journal(self.home)
        self.assertTrue(swapped["done"], "configuration parent replacement did not occur")
        self.assertTrue(config_dir.is_symlink())
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "external config sentinel must not be read")

    def test_status_rejects_config_replaced_by_symlink_during_hash(self):
        module = self.load_module()
        self.prepare_status_journal(module)
        outside = self.home / "external-config-sentinel"
        outside.write_text("external config sentinel must not be read", encoding="utf-8")
        real_open = os.open
        swapped = {"done": False}

        def swap_config_before_open(path, flags, *args, **kwargs):
            if path == self.config.name and kwargs.get("dir_fd") is not None and not swapped["done"]:
                self.config.unlink()
                self.config.symlink_to(outside)
                swapped["done"] = True
            return real_open(path, flags, *args, **kwargs)

        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch.object(module.os, "open", side_effect=swap_config_before_open):
                with self.assertRaisesRegex(module.SafetyError, "changed or became unsafe"):
                    module.inspect_restore_journal(self.home)
        self.assertTrue(swapped["done"], "configuration replacement did not occur")
        self.assertTrue(self.config.is_symlink())
        self.assertEqual(outside.read_text(encoding="utf-8"), "external config sentinel must not be read")

    def test_status_rejects_journal_parent_replaced_by_symlink_during_open(self):
        module = self.load_module()
        backup_root = module.backup_root(self.home)
        backup_root.mkdir(parents=True, exist_ok=True)
        journal = module.restore_journal_path(self.home)
        journal.write_text("{}", encoding="utf-8")
        journal.chmod(0o600)
        outside = self.home / "external-journal-directory"
        outside.mkdir()
        sentinel = outside / "restore-pending.json"
        sentinel.write_text("external sentinel must not be read", encoding="utf-8")
        real_open = os.open
        swapped = {"done": False}

        def swap_backup_parent(path, flags, *args, **kwargs):
            if path == "backups" and kwargs.get("dir_fd") is not None and not swapped["done"]:
                backup_root.rename(self.home / "backups-original")
                backup_root.symlink_to(outside, target_is_directory=True)
                swapped["done"] = True
            return real_open(path, flags, *args, **kwargs)

        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch.object(module.os, "open", side_effect=swap_backup_parent):
                with self.assertRaisesRegex(module.SafetyError, "path changed or became unsafe"):
                    module.inspect_restore_journal(self.home)
        self.assertTrue(swapped["done"], "backup-directory replacement did not occur")
        self.assertTrue(backup_root.is_symlink())
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "external sentinel must not be read")

    def test_status_rejects_journal_replaced_by_symlink_during_open(self):
        module = self.load_module()
        journal = module.restore_journal_path(self.home)
        journal.parent.mkdir(parents=True, exist_ok=True)
        journal.write_text("{}", encoding="utf-8")
        journal.chmod(0o600)
        sentinel = self.home / "external-journal-sentinel"
        sentinel.write_text("external sentinel must not be read", encoding="utf-8")
        real_open = os.open
        swapped = {"done": False}

        def swap_journal_before_open(path, flags, *args, **kwargs):
            if path == journal.name and kwargs.get("dir_fd") is not None and not swapped["done"]:
                journal.unlink()
                journal.symlink_to(sentinel)
                swapped["done"] = True
            return real_open(path, flags, *args, **kwargs)

        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with mock.patch.object(module.os, "open", side_effect=swap_journal_before_open):
                with self.assertRaisesRegex(module.SafetyError, "path changed or became unsafe"):
                    module.inspect_restore_journal(self.home)
        self.assertTrue(swapped["done"], "journal replacement did not occur")
        self.assertTrue(journal.is_symlink())
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "external sentinel must not be read")

    def test_status_rejects_journal_symlink(self):
        module = self.load_module()
        journal = module.restore_journal_path(self.home)
        journal.parent.mkdir(parents=True, exist_ok=True)
        target = self.home / "journal-target"
        target.write_text("{}")
        journal.symlink_to(target)
        with self.assertRaises(module.SafetyError):
            module.inspect_restore_journal(self.home)

if __name__ == "__main__":
    unittest.main()
