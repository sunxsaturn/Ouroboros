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
            ["appearance", "network", "waybar", "hyprland", "keybindings", "audio", "notifications", "sddm", "updates"],
        )
        network_page = page_by_key("network")
        self.assertEqual(network_page.state_title, "Core connection controls available")
        self.assertIn("NetworkManager", network_page.description)
        keybindings_page = page_by_key("keybindings")
        self.assertEqual(keybindings_page.title, "Keybindings")
        self.assertEqual(keybindings_page.state_title, "Available")
        self.assertIn("edit", keybindings_page.state_description.lower())
        self.assertIn("rolled back", keybindings_page.state_description.lower())
        self.assertEqual(len({page.key for page in PAGES}), len(PAGES))
        self.assertNotIn("customization", [page.key for page in PAGES])

    def test_only_implemented_sections_are_marked_available(self):
        available = {page.key for page in PAGES if page.state_title == "Available"}
        self.assertEqual(available, {"appearance", "audio", "keybindings", "sddm"})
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
        self.assertEqual(updates_page.state_title,"Download-only updates available")
        self.assertIn("neither action installs",updates_page.state_description.lower())
        self.assertIn("checkupdates --download",updates_page.state_description.lower())
        self.assertIn("--no-deploy",updates_page.state_description.lower())
        self.assertIn("automatically download",updates_page.state_description.lower())

    def test_appearance_page_uses_one_unified_broadsword_cursor_theme(self):
        app_source = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        cursor_source = (ROOT / "scripts" / "brand_cursor.py").read_text(encoding="utf-8")
        self.assertIn('"Ouroboros cursor"', app_source)
        self.assertIn("Royal broadsword", app_source)
        self.assertIn("30 px", app_source)
        self.assertNotIn("cursor_style_dropdown", app_source)
        self.assertNotIn("apply_cursor_style", app_source)
        self.assertIn('"broadsword": "Royal broadsword"', cursor_source)
        self.assertIn('DEFAULT_POINTER_STYLE = "broadsword"', cursor_source)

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

    def test_network_controls_are_live_and_do_not_accept_connection_secrets(self):
        app = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        backend = (ROOT / "scripts" / "settings" / "network.py").read_text(encoding="utf-8")
        self.assertIn("self._build_network_page()", app)
        self.assertIn("self._build_keybindings_page()", app)
        self.assertIn("network.set_wifi_enabled(", app)
        self.assertIn("network.activate_connection(", app)
        self.assertIn("network.deactivate_connection(", app)
        self.assertNotIn("password", backend.lower())

    def test_network_page_exposes_profile_name_speed_ipv6_and_full_editor(self):
        app = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        backend = (ROOT / "scripts" / "settings" / "network.py").read_text(encoding="utf-8")
        for text in ("Network name / SSID", "IPv6 method", "Ethernet speed negotiation",
                     "Manual link speed", "Duplex mode", "All NetworkManager options"):
            self.assertIn(text, app)
        for text in ("802-3-ethernet.auto-negotiate", "ipv6.method",
                     "connection.id", "connection edit", "open_connection_editor"):
            self.assertIn(text, backend)

    def test_keybindings_are_editable_and_transactionally_reloaded(self):
        app = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        backend = (ROOT / "scripts" / "settings" / "keybindings.py").read_text(encoding="utf-8")
        self.assertIn("Gtk.Entry()", app)
        self.assertIn("self.apply_keybinding_edit", app)
        self.assertIn("keybindings.apply_binding(", app)
        self.assertIn("hyprctl", backend)
        self.assertIn("rolled back", backend)
        self.assertIn("backup.", backend)

    def test_every_settings_category_has_a_real_builder_and_no_placeholder(self):
        source = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        for builder in (
            "_build_appearance_page",
            "_build_network_page",
            "_build_waybar_page",
            "_build_hyprland_page",
            "_build_keybindings_page",
            "_build_audio_page",
            "_build_notifications_page",
            "_build_sddm_page",
            "_build_updates_page",
        ):
            with self.subTest(builder=builder):
                self.assertIn(f"def {builder}(", source)
                self.assertIn(f"self.{builder}()", source)
        self.assertNotIn("_build_placeholder_page", source)

    def test_updates_page_exposes_only_unattended_update_status(self):
        app_source = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        update_source = (ROOT / "scripts" / "settings" / "updates.py").read_text(encoding="utf-8")
        updater_source = (ROOT / "scripts" / "maintenance" / "automatic-updates.py").read_text(encoding="utf-8")
        self.assertIn("automatically installs Arch and Flatpak updates", app_source)
        self.assertIn("refresh_auto_update_history", app_source)
        self.assertIn("read_auto_update_history", update_source)
        self.assertNotIn("Download available updates", app_source)
        self.assertNotIn("updates.download_updates()", app_source)
        self.assertNotIn("--download", update_source)
        self.assertIn('[pacman, "-Syu", "--noconfirm"]', updater_source)
        self.assertIn('update_flatpak_scope("--system"', updater_source)
        self.assertIn('update_flatpak_scope("--user"', updater_source)
        self.assertIn('"reboot_required": False', updater_source)

    def test_settings_application_source_compiles(self):
        source = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        compile(source, "scripts/settings/app.py", "exec")

    def test_unknown_settings_page_is_rejected(self):
        with self.assertRaises(KeyError):
            page_by_key("shell-command")


if __name__ == "__main__":
    unittest.main()
