"""Regression tests for the fixed physical desktop foundation package set."""
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


class BaseDesktopPackageTests(unittest.TestCase):
    def test_verified_desktop_and_media_tools_are_in_base_manifest(self):
        packages = {
            line.split("#", 1)[0].strip()
            for line in (ROOT / "manifests" / "base.txt").read_text(encoding="utf-8").splitlines()
            if line.split("#", 1)[0].strip()
        }
        self.assertTrue({
            "hyprlock",
            "swaync",
            "awww",
            "alsa-utils",
            "libva-utils",
        } <= packages)

    def test_idle_daemon_is_not_installed_by_default(self):
        packages = {
            line.split("#", 1)[0].strip()
            for line in (ROOT / "manifests" / "base.txt").read_text(encoding="utf-8").splitlines()
            if line.split("#", 1)[0].strip()
        }
        self.assertNotIn("hypridle", packages)

    def test_base_dry_run_includes_the_added_packages_without_changes(self):
        result = subprocess.run(
            ["bash", str(ROOT / "scripts" / "install" / "install-base.sh"), "--dry-run"],
            check=False, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PLAN ONLY", result.stdout)
        for package in ("hyprlock", "swaync", "awww", "alsa-utils", "libva-utils"):
            self.assertIn(package, result.stdout)


if __name__ == "__main__":
    unittest.main()
