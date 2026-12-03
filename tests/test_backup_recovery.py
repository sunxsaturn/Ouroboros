from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "scripts" / "maintenance" / "backup-recovery.py"


class BackupRecoveryTests(unittest.TestCase):
    def run_tool(self, home, *args):
        env = {**os.environ, "HOME": str(home)}
        return subprocess.run(
            [sys.executable, str(TOOL), *map(str, args)],
            capture_output=True,
            text=True,
            env=env,
            check=False,
            timeout=10,
        )

    def test_create_verify_and_restore_are_explicit(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            config = home / ".config" / "hypr" / "hyprland.lua"
            config.parent.mkdir(parents=True)
            config.write_text("original config\n", encoding="utf-8")

            created = self.run_tool(home, "create")
            self.assertEqual(created.returncode, 0, created.stderr)
            self.assertIn("created and verified", created.stdout)
            snapshots = list((home / ".local/share/arch-hyprland-desktop/backups").glob("snapshot-*"))
            self.assertEqual(len(snapshots), 1)

            verified = self.run_tool(home, "verify", snapshots[0])
            self.assertEqual(verified.returncode, 0, verified.stderr)
            self.assertIn("PASS", verified.stdout)

            config.write_text("changed config\n", encoding="utf-8")
            planned = self.run_tool(home, "restore", snapshots[0])
            self.assertEqual(planned.returncode, 0, planned.stderr)
            self.assertIn("PLAN ONLY", planned.stdout)
            self.assertEqual(config.read_text(encoding="utf-8"), "changed config\n")

            restored = self.run_tool(home, "restore", snapshots[0], "--apply")
            self.assertEqual(restored.returncode, 0, restored.stderr)
            self.assertEqual(config.read_text(encoding="utf-8"), "original config\n")
            snapshots_after_restore = list((home / ".local/share/arch-hyprland-desktop/backups").glob("snapshot-*"))
            self.assertEqual(len(snapshots_after_restore), 2)
            safety_copy = next(p for p in snapshots_after_restore if p != snapshots[0])
            self.assertEqual(
                (safety_copy / "files/.config/hypr/hyprland.lua").read_text(encoding="utf-8"),
                "changed config\n",
            )

    def test_oversized_manifest_is_rejected_before_parsing(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            config = home / ".config" / "hypr" / "hyprland.lua"
            config.parent.mkdir(parents=True)
            config.write_text("safe\n", encoding="utf-8")
            created = self.run_tool(home, "create")
            self.assertEqual(created.returncode, 0, created.stderr)
            snapshot = next((home / ".local/share/arch-hyprland-desktop/backups").glob("snapshot-*"))
            (snapshot / "manifest.json").write_bytes(b" " * (1024 * 1024 + 1))
            checked = self.run_tool(home, "verify", snapshot)
            self.assertEqual(checked.returncode, 4)
            self.assertIn("exceeds the 1 MiB safety limit", checked.stderr)

    def test_manifest_json_recursion_error_is_rejected_without_traceback(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            config = home / ".config" / "hypr" / "hyprland.lua"
            config.parent.mkdir(parents=True)
            config.write_text("safe\\n", encoding="utf-8")
            created = self.run_tool(home, "create")
            self.assertEqual(created.returncode, 0, created.stderr)
            snapshot = next((home / ".local/share/arch-hyprland-desktop/backups").glob("snapshot-*"))

            # Inject the decoder failure directly: JSON nesting limits vary by
            # Python build/runtime, so a byte-depth fixture is not portable.
            script = (
                "import importlib.util, sys; "
                "from unittest.mock import patch; "
                "spec = importlib.util.spec_from_file_location('backup_recovery', sys.argv[1]); "
                "module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module); "
                "patcher = patch.object(module.json, 'loads', side_effect=RecursionError('decoder depth')); "
                "patcher.start(); "
                "sys.argv = [sys.argv[1], 'verify', sys.argv[2]]; "
                "raise SystemExit(module.main())"
            )
            env = {**os.environ, "HOME": str(home)}
            checked = subprocess.run(
                [sys.executable, "-c", script, str(TOOL), str(snapshot)],
                capture_output=True,
                text=True,
                env=env,
                check=False,
            )
            self.assertEqual(checked.returncode, 4)
            self.assertIn("Cannot read snapshot manifest", checked.stderr)
            self.assertNotIn("Traceback", checked.stderr)

    def test_snapshot_checksum_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            config = home / ".config" / "hypr" / "hyprland.lua"
            config.parent.mkdir(parents=True)
            config.write_text("safe\n", encoding="utf-8")
            created = self.run_tool(home, "create")
            self.assertEqual(created.returncode, 0, created.stderr)
            snapshot = next((home / ".local/share/arch-hyprland-desktop/backups").glob("snapshot-*"))
            stored = snapshot / "files/.config/hypr/hyprland.lua"
            stored.write_text("tampered\n", encoding="utf-8")
            checked = self.run_tool(home, "verify", snapshot)
            self.assertEqual(checked.returncode, 4)
            self.assertIn("Checksum mismatch", checked.stderr)

    def test_snapshot_symlinked_payload_directory_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            config = home / ".config" / "hypr" / "hyprland.lua"
            config.parent.mkdir(parents=True)
            config.write_text("safe\\n", encoding="utf-8")
            created = self.run_tool(home, "create")
            self.assertEqual(created.returncode, 0, created.stderr)
            snapshot = next((home / ".local/share/arch-hyprland-desktop/backups").glob("snapshot-*"))
            payload = snapshot / "files/.config"
            payload.rename(snapshot / "files/config-real")
            payload.symlink_to(snapshot / "files/config-real", target_is_directory=True)
            checked = self.run_tool(home, "verify", snapshot)
            self.assertEqual(checked.returncode, 4)
            self.assertIn("symlink", checked.stderr.lower())

    def test_unsafe_manifest_mode_is_rejected_before_restore(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            config = home / ".config" / "hypr" / "hyprland.lua"
            config.parent.mkdir(parents=True)
            config.write_text("keep this config\\n", encoding="utf-8")
            created = self.run_tool(home, "create")
            self.assertEqual(created.returncode, 0, created.stderr)
            snapshot = next((home / ".local/share/arch-hyprland-desktop/backups").glob("snapshot-*"))
            manifest_path = snapshot / "manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["files"][0]["mode"] = 0o777
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            result = self.run_tool(home, "restore", snapshot, "--apply")
            self.assertEqual(result.returncode, 4)
            self.assertIn("Unsafe or invalid file mode", result.stderr)
            self.assertEqual(config.read_text(encoding="utf-8"), "keep this config\\n")

    def test_unsafe_source_permissions_are_rejected_without_snapshot(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            config = home / ".config" / "hypr" / "hyprland.lua"
            config.parent.mkdir(parents=True)
            config.write_text("private config\\n", encoding="utf-8")
            config.chmod(0o666)
            result = self.run_tool(home, "create")
            self.assertEqual(result.returncode, 4)
            self.assertIn("unsafe source permissions", result.stderr.lower())
            backup_root = home / ".local/share/arch-hyprland-desktop/backups"
            self.assertFalse(backup_root.exists())

    def test_restore_refuses_snapshot_outside_home(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp) / "home"
            outside = Path(temp) / "outside"
            home.mkdir()
            outside.mkdir()
            result = self.run_tool(home, "restore", outside)
            self.assertEqual(result.returncode, 4)
            self.assertIn("outside", result.stderr)

    def test_backup_scope_is_exact_and_has_no_path_specific_storage_exclusion(self):
        source = TOOL.read_text(encoding="utf-8")
        self.assertIn('ALLOWED_RELATIVE_PATHS = (".config/hypr/hyprland.lua",)', source)
        self.assertNotIn('Path("/mnt/storage")', source)
        self.assertIn("PLAN ONLY", source)
        self.assertIn('restore.add_argument("--apply"', source)


if __name__ == "__main__":
    unittest.main()
