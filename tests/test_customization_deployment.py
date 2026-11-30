from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "scripts" / "install" / "deploy-customization.py"


class CustomizationDeploymentTests(unittest.TestCase):
    def test_dry_run_does_not_create_user_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            env = {**os.environ, "HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config")}
            result = subprocess.run(
                [sys.executable, str(DEPLOY), "--dry-run"],
                check=False, capture_output=True, text=True, env=env, timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("PLAN ONLY", result.stdout)
            self.assertFalse((home / ".config").exists())
            self.assertFalse((home / ".local").exists())

    def test_dry_run_rejects_protected_storage_configuration(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            env = {**os.environ, "HOME": str(home), "XDG_CONFIG_HOME": "/mnt/storage/forbidden"}
            result = subprocess.run(
                [sys.executable, str(DEPLOY), "--dry-run"],
                check=False, capture_output=True, text=True, env=env, timeout=10,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("/mnt/storage", result.stderr)
            self.assertFalse((home / ".local").exists())


if __name__ == "__main__":
    unittest.main()
