from pathlib import Path
import ast
import json
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SettingsConfigurationTests(unittest.TestCase):
    def test_waybar_audio_selector_is_in_the_fixed_panel(self):
        config = json.loads((ROOT / "config" / "waybar" / "config.jsonc").read_text(encoding="utf-8"))
        self.assertIn("custom/audio", config["modules-right"])
        audio = config["custom/audio"]
        self.assertIn("--status", audio["exec"])
        self.assertIn("--menu", audio["on-click"])
        self.assertIn("custom/notifications", config["modules-right"])
        self.assertIn("mpris", config["modules-center"])
        self.assertIn("network", config["modules-right"])
        self.assertIn("bluetooth", config["modules-right"])
        self.assertIn("temperature", config["modules-right"])
        self.assertIn("disk", config["modules-right"])
        self.assertIn("/scripts/settings/audio.py", audio["exec"])
        self.assertIn("/scripts/settings/audio.py", audio["on-click"])
        self.assertNotIn("/scripts/customization/", audio["exec"] + audio["on-click"])
        self.assertTrue((ROOT / "scripts" / "settings" / "audio.py").is_file())
        self.assertEqual(audio["return-type"], "json")
        self.assertTrue(config["reload_style_on_change"])

    def test_settings_python_sources_are_syntax_valid(self):
        for relative in (
            "scripts/settings/app.py",
            "scripts/settings/navigation.py",
            "scripts/settings/appearance.py",
            "scripts/settings/audio.py",
            "scripts/settings/hyprland.py",
            "scripts/settings/keybindings.py",
            "scripts/settings/notifications.py",
            "scripts/settings/updates.py",
            "scripts/wallpaper/engine.py",
            "scripts/wallpaper/session.py",
            "scripts/wallpaper/app.py",
            "scripts/settings/appearance.py",
        ):
            source = (ROOT / relative).read_text(encoding="utf-8")
            with self.subTest(path=relative):
                ast.parse(source, filename=relative)

    def test_settings_application_uses_navigation_model_and_stack_sidebar(self):
        app = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        self.assertIn("navigation.PAGES", app)
        self.assertIn("self._build_notifications_page()", app)
        self.assertIn("self._build_updates_page()", app)
        wallpaper_app = (ROOT / "scripts" / "wallpaper" / "app.py").read_text(encoding="utf-8")
        self.assertIn("Live-session acceptance", wallpaper_app)
        self.assertIn("session.collect_session()", wallpaper_app)
        self.assertIn("session.collect_wallpaper_state()", wallpaper_app)
        self.assertIn("do not change wallpapers", wallpaper_app)
        self.assertIn("Gtk.StackSidebar()", app)
        self.assertIn("stack_sidebar.set_stack(self.stack)", app)
        self.assertIn("self.stack.add_titled(child, spec.key, spec.title)", app)

    def test_waybar_has_light_and_dark_portal_stylesheets(self):
        themes = ROOT / "config" / "waybar" / "themes"
        light = (themes / "light.css").read_text(encoding="utf-8").lower()
        dark = (themes / "dark.css").read_text(encoding="utf-8").lower()
        for stylesheet in (light, dark):
            self.assertIn("#waybar", stylesheet)
            css = re.sub(r"/[*].*?[*]/", "", stylesheet, flags=re.DOTALL)
            forbidden = {"#ffff00", "#ffa500", "#a52a2a", "yellow", "orange", "brown"}
            self.assertFalse(forbidden.intersection(css.split()))

    def test_hyprland_exports_qt_platform_theme_fallbacks(self):
        config = (ROOT / "config" / "hyprland" / "hyprland.lua").read_text(encoding="utf-8")
        self.assertIn('hl.env("QT_QPA_PLATFORMTHEME", "qt5ct:qt6ct")', config)
        self.assertIn('"scripts/wallpaper/engine.py"', (ROOT / "scripts/install/deploy-settings.py").read_text(encoding="utf-8"))
        wallpaper_app = (ROOT / "scripts" / "wallpaper" / "app.py").read_text(encoding="utf-8")
        self.assertIn("Next change:", wallpaper_app)
        self.assertIn("Wallpaper Studio", wallpaper_app)
        self.assertIn("#090c14", wallpaper_app)
        self.assertIn("#f5f7fb", wallpaper_app)
        self.assertIn("changed::color-scheme", wallpaper_app)
        self.assertIn("monitor_directory", wallpaper_app)
        self.assertNotIn("Fenrir", wallpaper_app)
        self.assertIn("def clear_folder(", wallpaper_app)
        self.assertIn("datetime.fromtimestamp", wallpaper_app)
        self.assertIn('pcall(require, "arch-hyprland-desktop.studio")', config)
        self.assertIn("animation_preset", (ROOT / "scripts/settings/hyprland.py").read_text(encoding="utf-8"))
        settings_app = (ROOT / "scripts/settings/app.py").read_text(encoding="utf-8")
        self.assertIn("apply_waybar_layout_preset", settings_app)
        self.assertIn("move_waybar_module", settings_app)
        self.assertIn("Custom module order", settings_app)
        self.assertIn("module_sequence", settings_app)
        self.assertIn('notify::selected", self.waybar_module_order_changed', settings_app)
        self.assertIn("def waybar_module_order_changed(", settings_app)
        self.assertIn('"Keyboard shortcuts"', settings_app)
        self.assertIn("Gtk.SearchEntry()", settings_app)
        self.assertIn("filter_rows", settings_app)
        self.assertIn("Network / transfer speed", settings_app)
        self.assertIn("System temperature", settings_app)
        self.assertIn("self.waybar_module_labels[key] for key in waybar.MODULE_KEYS", settings_app)
        self.assertIn("return self.app.run(sys.argv)", settings_app)
        self.assertIn("def move_module(", (ROOT / "scripts/settings/waybar.py").read_text(encoding="utf-8"))
        self.assertIn("MODULE_ORDER_PRESETS", (ROOT / "scripts/settings/waybar.py").read_text(encoding="utf-8"))
        self.assertIn('pcall(require, "arch-hyprland-desktop.palette")', config)
        deployer = (ROOT / "scripts/install/deploy-settings.py").read_text(encoding="utf-8")
        self.assertIn('"scripts/settings/hyprland.py"', deployer)
        self.assertIn('"scripts/settings/notifications.py"', deployer)
        self.assertIn('"scripts/settings/updates.py"', deployer)
        self.assertIn('"scripts/settings/keybindings.py"', deployer)
        self.assertIn('"scripts/settings/audio.py"', deployer)

    def test_unified_installer_previews_and_deploys_settings(self):
        installer = (ROOT / "install.sh").read_text(encoding="utf-8")
        self.assertIn('python "$ROOT/scripts/install/deploy-settings.py" --dry-run', installer)
        self.assertIn('python "$ROOT/scripts/install/deploy-settings.py"', installer)
        self.assertIn("scripts/install/deploy-settings.py", installer.split("for required in", 1)[1].split("; do", 1)[0])


if __name__ == "__main__":
    unittest.main()
