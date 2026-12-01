from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from settings import appearance, waybar  # noqa: E402


class AppearanceControllerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name) / "home"
        self.home.mkdir()
        self.config = self.home / ".config"
        self.state = self.home / ".local" / "state"
        self.values = {
            "color-scheme": "'default'",
            "gtk-theme": "'Adwaita'",
        }
        self.keys = set(self.values)
        self.runner_calls = []

        def runner(argv, **kwargs):
            self.runner_calls.append(argv)
            if argv[:3] == ["gsettings", "list-keys", appearance.SCHEMA]:
                return subprocess.CompletedProcess(argv, 0, stdout="\n".join(sorted(self.keys)) + "\n", stderr="")
            if argv[:3] == ["gsettings", "get", appearance.SCHEMA]:
                return subprocess.CompletedProcess(argv, 0, stdout=self.values[argv[3]] + "\n", stderr="")
            if argv[:3] == ["gsettings", "set", appearance.SCHEMA]:
                self.values[argv[3]] = argv[4]
                return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")
            if argv and argv[0] == "gdbus":
                value = {"default": 0, "'prefer-dark'": 1, "'prefer-light'": 2}.get(self.values["color-scheme"], 0)
                return subprocess.CompletedProcess(argv, 0, stdout=f"(<uint32 {value}>,)\n", stderr="")
            return subprocess.CompletedProcess(argv, 1, stdout="", stderr="unexpected command")

        self.runner = runner
        self.env = patch.dict(os.environ, {
            "HOME": str(self.home),
            "XDG_CONFIG_HOME": str(self.config),
            "XDG_STATE_HOME": str(self.state),
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        self.reload = patch.object(appearance, "_reload_waybar")
        self.reload.start()
        self.addCleanup(self.reload.stop)
        self.which = patch.object(appearance.shutil, "which", return_value=None)
        self.which.start()
        self.addCleanup(self.which.stop)

    def tearDown(self):
        self.temp.cleanup()

    def test_set_dark_sets_gsettings_and_portal_value(self):
        result = appearance.set_mode("dark", runner=self.runner, root=ROOT)
        self.assertEqual(self.values["color-scheme"], "'prefer-dark'")
        self.assertEqual(self.values["gtk-theme"], "'Adwaita'")
        self.assertEqual(result["portal"], 1)
        self.assertEqual(appearance.get_mode(runner=self.runner), "dark")

    def test_system_restores_original_user_settings(self):
        appearance.set_mode("dark", runner=self.runner, root=ROOT)
        result = appearance.set_mode("system", runner=self.runner, root=ROOT)
        self.assertEqual(self.values["color-scheme"], "'default'")
        self.assertEqual(self.values["gtk-theme"], "'Adwaita'")
        self.assertEqual(result["palette"], "light")
        self.assertEqual(appearance.get_mode(runner=self.runner), "system")

    def test_failed_qt_update_rolls_back_gtk_and_settings(self):
        with patch.object(
            appearance,
            "_write_qt_palette",
            side_effect=appearance.AppearanceError("simulated Qt write failure"),
        ):
            with self.assertRaises(appearance.AppearanceError):
                appearance.set_mode("dark", runner=self.runner, root=ROOT)
        self.assertEqual(self.values["color-scheme"], "'default'")
        self.assertEqual(self.values["gtk-theme"], "'Adwaita'")
        gtk3 = self.config / "gtk-3.0" / "settings.ini"
        self.assertFalse(gtk3.exists())

    def test_saved_waybar_theme_and_typography_survive_global_appearance_changes(self):
        waybar_root = self.config / "waybar"
        waybar_root.mkdir(parents=True)
        state_root = self.config / "arch-hyprland-desktop"
        state_root.mkdir(parents=True)
        preferences = waybar.default_preferences()
        preferences.update({"theme": "light", "font_family": "DejaVu Sans", "font_size": 17})
        state_file = state_root / "waybar.json"
        state_file.write_text(json.dumps({"schema": 1, **preferences}), encoding="utf-8")
        managed_state = {
            "files": {
                "waybar": {
                    "exists": True,
                    "content": "",
                    "mode": 0o600,
                    "last_written_sha256": "",
                }
            }
        }
        with patch.object(waybar, "available_fonts", return_value=("Noto Sans", "DejaVu Sans")), patch.object(
            waybar, "available_nerd_font", return_value=None
        ):
            appearance._write_waybar_fallback_palette("dark", ROOT, managed_state)
        stylesheet = (waybar_root / "style.css").read_text(encoding="utf-8")
        self.assertIn("rgba(244, 247, 253", stylesheet)
        self.assertIn('font-family: "DejaVu Sans", sans-serif;', stylesheet)
        self.assertIn("font-size: 17px;", stylesheet)

    def test_appearance_state_is_private(self):
        appearance.set_mode("light", runner=self.runner, root=ROOT)
        state_file = self.state / "arch-hyprland-desktop" / "appearance.json"
        self.assertTrue(state_file.is_file())
        self.assertEqual(state_file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(state_file.read_text())["mode"], "light")

    def test_invalid_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            appearance.set_mode("sepia", runner=self.runner, root=ROOT)

    def test_protected_storage_config_home_is_refused(self):
        with patch.dict(os.environ, {"XDG_CONFIG_HOME": "/mnt/storage/forbidden"}):
            with self.assertRaises(appearance.AppearanceError):
                appearance._config_home()

    def test_qt_configuration_preserves_existing_sections_and_uses_custom_palette(self):
        qt_root = self.config / "qt6ct"
        qt_root.mkdir(parents=True)
        config_file = qt_root / "qt6ct.conf"
        config_file.write_text("[Appearance]\nicon_theme=Papirus\n\n[Interface]\nmenus_have_icons=true\n", encoding="utf-8")
        state = {"files": {"qt6": {"exists": True, "content": "", "mode": 0o600, "last_written_sha256": ""}}}
        with patch.object(appearance.shutil, "which", return_value="/usr/bin/qt6ct"):
            written = appearance._write_qt_palette("6", "dark", ROOT, "dark", state)
        self.assertTrue(written)
        value = config_file.read_text(encoding="utf-8")
        self.assertIn("icon_theme = Papirus", value)
        self.assertIn("menus_have_icons = true", value)
        self.assertIn("custom_palette = true", value)
        self.assertIn("arch-hyprland.conf", value)
        palette = self.state / "arch-hyprland-desktop" / "generated" / "qt6ct" / "arch-hyprland.conf"
        self.assertTrue(palette.is_file())
        self.assertEqual(palette.stat().st_mode & 0o777, 0o600)
        self.assertNotIn("#ffffb", palette.read_text(encoding="utf-8").lower())


if __name__ == "__main__":
    unittest.main()
