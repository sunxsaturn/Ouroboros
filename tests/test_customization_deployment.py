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

    def test_apply_deploys_waybar_and_customization_with_backups(self):
        import importlib.util
        from unittest.mock import patch
        import json

        spec = importlib.util.spec_from_file_location("deploy_customization", DEPLOY)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            config = home / ".config"
            waybar = config / "waybar"
            waybar.mkdir(parents=True)
            old_style = waybar / "style.css"
            old_style.write_text("/* user stylesheet */\n", encoding="utf-8")
            with patch.object(module.os, "geteuid", return_value=1000), patch.object(module, "reload_waybar"):
                module.deploy(ROOT, home)

            config_data = json.loads((waybar / "config.jsonc").read_text(encoding="utf-8"))
            self.assertIn("custom/audio", config_data["modules-right"])
            self.assertTrue(config_data["reload_style_on_change"])
            self.assertIn("--status", config_data["custom/audio"]["exec"])
            self.assertTrue((waybar / "style-dark.css").is_file())
            self.assertTrue((waybar / "style-light.css").is_file())
            self.assertEqual(old_style.read_text(encoding="utf-8"), "/* Arch Hyprland Desktop — dark palette. No yellow, orange or brown. */\n* {\n  border: none;\n")
            backups = list(waybar.glob("style.css.backup.*"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_text(encoding="utf-8"), "/* user stylesheet */\n")
            entry = home / ".local/share/applications/org.archhyprland.Customization.desktop"
            self.assertTrue(entry.is_file())
            self.assertIn("Arch Hyprland Customization", entry.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
