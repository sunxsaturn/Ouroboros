from __future__ import annotations

from pathlib import Path
import importlib.util
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
DEPLOY_PATH = ROOT / "scripts/install/deploy-settings.py"
SPEC = importlib.util.spec_from_file_location("ouroboros_deploy_settings_h510", DEPLOY_PATH)
assert SPEC and SPEC.loader
deploy_settings = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(deploy_settings)


class H510DeploymentTests(unittest.TestCase):
    def test_wireplumber_dropin_deploy_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary)
            config_home = home / ".config"
            rule = (ROOT / "config/wireplumber/51-h510-soft-mixer.conf").read_bytes()
            changed, backup = deploy_settings._install_h510_wireplumber_rule(
                config_home, home, rule
            )
            target = config_home / "wireplumber/wireplumber.conf.d/51-h510-soft-mixer.conf"
            self.assertTrue(changed)
            self.assertIsNone(backup)
            self.assertEqual(target.read_bytes(), rule)

            changed_again, backup_again = deploy_settings._install_h510_wireplumber_rule(
                config_home, home, rule
            )
            self.assertFalse(changed_again)
            self.assertIsNone(backup_again)

    def test_wireplumber_dropin_replaces_changed_file_with_backup(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary)
            config_home = home / ".config"
            target = config_home / "wireplumber/wireplumber.conf.d/51-h510-soft-mixer.conf"
            target.parent.mkdir(parents=True)
            target.write_text("# previous version\n", encoding="utf-8")
            rule = (ROOT / "config/wireplumber/51-h510-soft-mixer.conf").read_bytes()

            changed, backup = deploy_settings._install_h510_wireplumber_rule(
                config_home, home, rule
            )
            self.assertTrue(changed)
            self.assertIsNotNone(backup)
            self.assertEqual(backup.read_text(encoding="utf-8"), "# previous version\n")
            self.assertEqual(target.read_bytes(), rule)

    def test_settings_bundle_includes_audio_controller_and_wireplumber_profile(self):
        self.assertIn("scripts/audio/volume.py", deploy_settings.SOURCE_FILES)
        self.assertIn("config/wireplumber/51-h510-soft-mixer.conf", deploy_settings.SOURCE_FILES)


if __name__ == "__main__":
    unittest.main()
