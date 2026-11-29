from pathlib import Path
import sys
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "ci"))
import validate_manifest  # noqa: E402


class ProjectManifestTests(unittest.TestCase):
    def test_base_manifest_is_nonempty_and_unique(self):
        packages = validate_manifest.read_packages(ROOT / "manifests" / "base.txt")
        self.assertGreater(len(packages), 10)
        self.assertEqual(len(packages), len(set(packages)))

    def test_safety_defaults(self):
        packages = validate_manifest.validate()
        config = tomllib.loads((ROOT / "config" / "desktop.toml").read_text(encoding="utf-8"))
        self.assertIn("/mnt/storage", config["storage"]["protected_paths"])
        self.assertFalse(config["session"]["automatic_screen_off"])
        self.assertFalse(config["session"]["inactivity_lock"])
        self.assertEqual(config["keyboard"]["variant"], "intl")
        self.assertIn("hyprland", packages)

    def test_monitor_config_uses_discovered_preferred_mode(self):
        text = (ROOT / "config" / "hyprland" / "monitors.conf").read_text(encoding="utf-8")
        self.assertIn("monitor = ,preferred,auto,1", text)
        active_lines = [line for line in text.splitlines() if not line.lstrip().startswith("#")]
        self.assertNotIn("monitor = DP-1,2560x1440@155,0x0,1", active_lines)


if __name__ == "__main__":
    unittest.main()
