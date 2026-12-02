import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from settings.navigation import PAGES, page_by_key  # noqa: E402


class SettingsNavigationTests(unittest.TestCase):
    def test_settings_navigation_has_one_central_set_of_sections(self):
        self.assertEqual(
            [page.key for page in PAGES],
            ["appearance", "waybar", "hyprland", "audio", "notifications", "sddm", "updates"],
        )
        self.assertEqual(len({page.key for page in PAGES}), len(PAGES))
        self.assertNotIn("customization", [page.key for page in PAGES])

    def test_only_implemented_sections_are_marked_available(self):
        available = {page.key for page in PAGES if page.state_title == "Available"}
        self.assertEqual(available, {"appearance", "audio", "sddm"})
        waybar = page_by_key("waybar")
        self.assertEqual(waybar.state_title, "Core editor available")
        self.assertIn("installed-font selection", waybar.state_description.lower())
        self.assertIn("restore defaults", waybar.state_description.lower())
        self.assertIn("left/center/right placement", waybar.state_description.lower())
        self.assertIn("clock formats", waybar.state_description.lower())
        self.assertNotEqual(waybar.state_title, "Available")
        hyprland_page = page_by_key("hyprland")
        self.assertEqual(hyprland_page.state_title, "Core Studio available")
        self.assertIn("live-value verification", hyprland_page.state_description.lower())
        notifications_page = page_by_key("notifications")
        self.assertEqual(notifications_page.state_title, "Core styling available")
        self.assertIn("restore defaults", notifications_page.state_description.lower())
        sddm_page = page_by_key("sddm")
        self.assertEqual(sddm_page.title, "Login Screen")
        self.assertEqual(sddm_page.state_title, "Available")
        self.assertIn("test-mode", sddm_page.state_description.lower())
        self.assertIn("polkit", sddm_page.state_description.lower())
        self.assertIn("authentication", sddm_page.state_description.lower())
        updates_page=page_by_key("updates")
        self.assertEqual(updates_page.state_title,"Read-only checks available")
        self.assertIn("does not install",updates_page.state_description.lower())

    def test_audio_device_management_uses_qpwgraph_labels_and_hardware_profiles(self):
        app_source = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        audio_source = (ROOT / "scripts" / "settings" / "audio.py").read_text(encoding="utf-8")
        self.assertIn("QPWGraph", app_source)
        self.assertIn("Gtk.Switch()", app_source)
        self.assertIn("audio.set_device_profile(", app_source)
        self.assertIn("audio.remember_audio_profile(", app_source)
        self.assertNotIn("Friendly name", app_source)
        self.assertNotIn("def save_audio_name", app_source)
        self.assertNotIn("def restore_audio_name", app_source)
        self.assertIn("parse_pipewire_audio_graph", audio_source)
        self.assertIn("parse_wpctl_profiles", audio_source)
        self.assertIn("wpctl", audio_source)
        self.assertNotIn("rename:output:", audio_source)
        self.assertNotIn("rename:input:", audio_source)
        self.assertNotIn("def _prompt_fuzzel_text", audio_source)

    def test_settings_application_source_compiles(self):
        source = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        compile(source, "scripts/settings/app.py", "exec")

    def test_unknown_settings_page_is_rejected(self):
        with self.assertRaises(KeyError):
            page_by_key("shell-command")


if __name__ == "__main__":
    unittest.main()
