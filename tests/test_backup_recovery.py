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

    def test_restore_refuses_snapshot_outside_home(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp) / "home"
            outside = Path(temp) / "outside"
            home.mkdir()
            outside.mkdir()
            result = self.run_tool(home, "restore", outside)
            self.assertEqual(result.returncode, 4)
            self.assertIn("outside", result.stderr)

    def test_backup_scope_is_exact_and_excludes_storage(self):
        source = TOOL.read_text(encoding="utf-8")
        self.assertIn('ALLOWED_RELATIVE_PATHS = (".config/hypr/hyprland.lua",)', source)
        self.assertIn('Path("/mnt/storage")', source)
        self.assertIn("PLAN ONLY", source)
        self.assertIn('restore.add_argument("--apply"', source)


if __name__ == "__main__":
    unittest.main()
