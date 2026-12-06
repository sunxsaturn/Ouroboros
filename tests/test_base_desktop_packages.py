"""Regression tests for the fixed physical desktop foundation package set."""
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
ADDITIONAL_PACKAGES = {
    "hyprlock",
    "swaync",
    "awww",
    "alsa-utils",
    "libva-utils",
    "pacman-contrib",
    "fakeroot",
}
CUSTOMIZATION_PACKAGES = {
    "gsettings-desktop-schemas",
    "qt5ct",
    "qt6ct",
}
ARCHIVE_PACKAGES = {
    "thunar-archive-plugin",
    "xarchiver",
    "unzip",
}


def base_packages() -> set[str]:
    return {
        line.split("#", 1)[0].strip()
        for line in (ROOT / "manifests" / "base.txt").read_text(encoding="utf-8").splitlines()
        if line.split("#", 1)[0].strip()
    }


class BaseDesktopPackageTests(unittest.TestCase):
    def test_host_verified_desktop_and_media_tools_are_in_base_manifest(self):
        self.assertTrue(ADDITIONAL_PACKAGES <= base_packages())

    def test_official_appearance_integration_packages_are_in_base_manifest(self):
        self.assertTrue(CUSTOMIZATION_PACKAGES <= base_packages())

    def test_thunar_archive_menu_and_zip_backend_are_in_base_manifest(self):
        self.assertTrue(ARCHIVE_PACKAGES <= base_packages())

    def test_polkit_authentication_agent_is_installed_and_started_in_hyprland(self):
        self.assertIn("polkit", base_packages())
        self.assertIn("polkit-gnome", base_packages())
        config = (ROOT / "config" / "hyprland" / "hyprland.lua").read_text(encoding="utf-8")
        self.assertIn(
            'hl.exec_cmd("/usr/lib/polkit-gnome/polkit-gnome-authentication-agent-1")',
            config,
        )

    def test_idle_daemon_is_not_installed_by_default(self):
        self.assertNotIn("hypridle", base_packages())

    def test_base_installer_qualifies_package_queries_and_install_targets(self):
        installer = (ROOT / "scripts" / "install" / "install-base.sh").read_text(encoding="utf-8")
        self.assertIn('pacman -Si "$repository/$package"', installer)
        self.assertIn('PACMAN_TARGETS+=("$official_target")', installer)
        self.assertIn('pacman -Syu --needed --noconfirm "${PACMAN_TARGETS[@]}"', installer)
        self.assertNotIn('pacman -Si "$package"', installer)


    def test_streamed_installer_routes_bootstrap_and_apply_input_to_tty_without_prompt(self):
        installer = (ROOT / "install.sh").read_text(encoding="utf-8")
        self.assertIn("sudo pacman -S --needed --noconfirm git python </dev/tty", installer)
        self.assertIn("if ! exec </dev/tty; then", installer)
        self.assertIn('Automatic installation mode:', installer)
        self.assertNotIn('Continue? [y/N]', installer)
        self.assertNotIn('case "$answer" in', installer)
        self.assertLess(installer.index("if ! exec </dev/tty; then"), installer.index('project-update-transaction.py" --apply'))

    def test_base_dry_run_includes_added_packages_without_changes(self):
        result = subprocess.run(
            ["bash", str(ROOT / "scripts" / "install" / "install-base.sh"), "--dry-run"],
            check=False,
            capture_output=True,
            text=True,
            timeout=20,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PLAN ONLY", result.stdout)
        for package in ADDITIONAL_PACKAGES | CUSTOMIZATION_PACKAGES | ARCHIVE_PACKAGES:
            self.assertIn(package, result.stdout)


if __name__ == "__main__":
    unittest.main()
