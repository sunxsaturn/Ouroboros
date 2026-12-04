from __future__ import annotations

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from power_menu import app as power_menu  # noqa: E402
from settings import app as settings_app  # noqa: E402
from control_center import app as control_center  # noqa: E402
from wallpaper import app as wallpaper_app  # noqa: E402


class ExistingWindow:
    def __init__(self, visible: bool = True):
        self.visible = visible
        self.present_count = 0

    def get_visible(self):
        return self.visible

    def present(self):
        self.present_count += 1


class SingleInstanceApplicationTests(unittest.TestCase):
    def assert_activation_presents_existing_window(self, application_class, method_name):
        instance = object.__new__(application_class)
        window = ExistingWindow(visible=True)
        instance.window = window
        getattr(instance, method_name)(None)
        self.assertEqual(window.present_count, 1)

    def test_power_menu_reuses_its_existing_window(self):
        self.assert_activation_presents_existing_window(power_menu.PowerMenu, "activate")

    def test_settings_reuses_its_existing_window(self):
        self.assert_activation_presents_existing_window(settings_app.SettingsApplication, "activate")

    def test_control_center_reuses_its_existing_window(self):
        self.assert_activation_presents_existing_window(
            control_center.ControlCenterApplication, "_activate"
        )

    def test_wallpaper_studio_reuses_its_existing_window(self):
        self.assert_activation_presents_existing_window(
            wallpaper_app.WallpaperApplication, "activate"
        )

    def test_all_bundled_gtk_apps_are_unique_applications(self):
        sources = (
            Path(power_menu.__file__).read_text(encoding="utf-8"),
            Path(settings_app.__file__).read_text(encoding="utf-8"),
            Path(control_center.__file__).read_text(encoding="utf-8"),
            Path(wallpaper_app.__file__).read_text(encoding="utf-8"),
        )
        for source in sources:
            self.assertIn("Gtk.Application(", source)
            self.assertIn("ApplicationFlags.DEFAULT_FLAGS", source)
            self.assertNotIn("ApplicationFlags.NON_UNIQUE", source)


if __name__ == "__main__":
    unittest.main()
