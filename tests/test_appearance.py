import ast
import configparser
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
            "HYPRLAND_INSTANCE_SIGNATURE": "",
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

    def test_appearance_controller_has_one_effective_palette_resolver(self):
        path = ROOT / "scripts/settings/appearance.py"
        module = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        definitions = [node.name for node in module.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
        self.assertEqual(definitions.count("get_effective_palette_mode"), 1)
    def test_first_run_default_applies_dark_once(self):
        result = appearance.ensure_default_mode(runner=self.runner, root=ROOT)
        self.assertTrue(result["changed"])
        self.assertEqual(result["mode"], "dark")
        self.assertEqual(appearance.get_mode(runner=self.runner), "dark")

    def test_first_run_default_repairs_legacy_non_dark_preferences(self):
        calls_before = len(self.runner_calls)
        result = appearance.ensure_default_mode(runner=self.runner, root=ROOT)
        self.assertTrue(result["changed"])
        self.assertEqual(result["mode"], "dark")
        self.assertEqual(self.values["color-scheme"], "'prefer-dark'")
        calls_after = len(self.runner_calls)
        self.assertGreater(calls_after, calls_before)
        second = appearance.ensure_default_mode(runner=self.runner, root=ROOT)
        self.assertFalse(second["changed"])

    def test_set_dark_sets_gsettings_and_portal_value(self):
        result = appearance.set_mode("dark", runner=self.runner, root=ROOT)
        self.assertEqual(self.values["color-scheme"], "'prefer-dark'")
        self.assertEqual(self.values["gtk-theme"], "'Ouroboros-Obsidian'")
        self.assertEqual(result["portal"], 1)
        gtk3 = (self.config / "gtk-3.0" / "settings.ini").read_text(encoding="utf-8")
        gtk4 = (self.config / "gtk-4.0" / "settings.ini").read_text(encoding="utf-8")
        for value in (gtk3, gtk4):
            self.assertIn("gtk-theme-name = Ouroboros-Obsidian", value)
            self.assertIn("gtk-application-prefer-dark-theme = true", value)
        self.assertEqual(appearance.get_mode(runner=self.runner), "dark")

    def test_light_and_system_modes_are_rejected(self):
        for mode in ("light", "system"):
            with self.subTest(mode=mode):
                with self.assertRaises(ValueError):
                    appearance.set_mode(mode, runner=self.runner, root=ROOT)
        self.assertEqual(self.values["color-scheme"], "'default'")
        self.assertEqual(self.values["gtk-theme"], "'Adwaita'")

    def test_refresh_cli_reconciles_known_brand_changes_before_reapplying(self):
        calls = []
        with patch.object(appearance, "get_mode", return_value="dark"), patch.object(
            appearance, "reconcile_managed_gtk_settings", side_effect=lambda: calls.append("reconcile")
        ), patch.object(
            appearance, "set_mode", side_effect=lambda mode: calls.append("apply") or {"mode": mode, "palette": "dark"}
        ):
            self.assertEqual(appearance.main(["--refresh"]), 0)
        self.assertEqual(calls, ["reconcile", "apply"])

    def test_gtk_settings_reconciliation_adopts_exact_arcana_icon_cursor_changes(self):
        appearance.set_mode("dark", runner=self.runner, root=ROOT)
        for name, path in (
            ("gtk3", self.config / "gtk-3.0" / "settings.ini"),
            ("gtk4", self.config / "gtk-4.0" / "settings.ini"),
        ):
            data = path.read_bytes()
            for key, value in appearance.BRAND_GTK_SETTINGS:
                data = appearance._merge_gtk_brand_setting(data, key, value)
            path.write_bytes(data)
        self.assertTrue(appearance.reconcile_managed_gtk_settings())
        state = appearance._load_state()
        for name, path in (
            ("gtk3", self.config / "gtk-3.0" / "settings.ini"),
            ("gtk4", self.config / "gtk-4.0" / "settings.ini"),
        ):
            self.assertEqual(
                state["files"][name]["last_written_sha256"],
                appearance.hashlib.sha256(path.read_bytes()).hexdigest(),
            )

    def test_gtk_settings_reconciliation_migrates_previous_adwaita_hash(self):
        appearance.set_mode("dark", runner=self.runner, root=ROOT)
        state = appearance._load_state()
        paths = {
            "gtk3": self.config / "gtk-3.0" / "settings.ini",
            "gtk4": self.config / "gtk-4.0" / "settings.ini",
        }
        for name, path in paths.items():
            record = state["files"][name]
            previous = appearance._render_gtk_settings_from_baseline(record, "Adwaita", "dark")
            record["last_written_sha256"] = appearance.hashlib.sha256(previous).hexdigest()
            current = previous
            for key, value in appearance.BRAND_GTK_SETTINGS:
                current = appearance._merge_gtk_brand_setting(current, key, value)
            path.write_bytes(current)
        appearance._atomic_write(
            appearance._state_file(),
            (json.dumps(state, indent=2, sort_keys=True) + "\n").encode("utf-8"),
        )
        self.assertTrue(appearance.reconcile_managed_gtk_settings())
        saved = appearance._load_state()
        for name, path in paths.items():
            self.assertEqual(
                saved["files"][name]["last_written_sha256"],
                appearance.hashlib.sha256(path.read_bytes()).hexdigest(),
            )

    def test_legacy_state_without_gtk4_baseline_is_migrated_safely(self):
        appearance.set_mode("dark", runner=self.runner, root=ROOT)
        state = appearance._load_state()
        gtk4 = self.config / "gtk-4.0" / "settings.ini"
        # Simulate a saved state created by a version that did not track GTK4 settings.ini.
        state["files"].pop("gtk4")
        appearance._atomic_write(
            appearance._state_file(),
            (json.dumps(state, indent=2, sort_keys=True) + "\n").encode("utf-8"),
        )
        appearance._write_gtk3_settings("dark", "dark", state)
        baseline = state["files"]["gtk4"]
        self.assertTrue(baseline["exists"])
        self.assertIn(
            "Ouroboros-Obsidian",
            appearance.base64.b64decode(baseline["content"], validate=True).decode("utf-8"),
        )
        appearance._atomic_write(
            appearance._state_file(),
            (json.dumps(state, indent=2, sort_keys=True) + "\n").encode("utf-8"),
        )
        for name, path in (
            ("gtk3", self.config / "gtk-3.0" / "settings.ini"),
            ("gtk4", gtk4),
        ):
            data = path.read_bytes()
            for key, value in appearance.BRAND_GTK_SETTINGS:
                data = appearance._merge_gtk_brand_setting(data, key, value)
            path.write_bytes(data)
        self.assertTrue(appearance.reconcile_managed_gtk_settings())

    def test_gtk_settings_reconciliation_preserves_unrelated_user_edits(self):
        appearance.set_mode("dark", runner=self.runner, root=ROOT)
        gtk3 = self.config / "gtk-3.0" / "settings.ini"
        data = gtk3.read_bytes()
        for key, value in appearance.BRAND_GTK_SETTINGS:
            data = appearance._merge_gtk_brand_setting(data, key, value)
        customized = data + b"gtk-font-name = User Changed\n"
        gtk3.write_bytes(customized)

        self.assertTrue(appearance.reconcile_managed_gtk_settings())
        self.assertEqual(gtk3.read_bytes(), customized)
        state = appearance._load_state()
        self.assertEqual(
            state["files"]["gtk3"]["last_written_sha256"],
            appearance.hashlib.sha256(customized).hexdigest(),
        )

    def test_gtk_settings_reconciliation_ignores_widget_theme_and_dark_mode_changes(self):
        appearance.set_mode("dark", runner=self.runner, root=ROOT)
        paths = (
            self.config / "gtk-3.0" / "settings.ini",
            self.config / "gtk-4.0" / "settings.ini",
        )
        for path in paths:
            data = path.read_bytes()
            data = data.replace(
                b"gtk-theme-name = Ouroboros-Obsidian",
                b"gtk-theme-name = User-Selected-Theme",
            )
            data = data.replace(
                b"gtk-application-prefer-dark-theme = true",
                b"gtk-application-prefer-dark-theme = false",
            )
            for key, value in appearance.BRAND_GTK_SETTINGS:
                data = appearance._merge_gtk_brand_setting(data, key, value)
            path.write_bytes(data)

        self.assertTrue(appearance.reconcile_managed_gtk_settings())
        for path in paths:
            content = path.read_bytes()
            self.assertIn(b"gtk-theme-name = User-Selected-Theme", content)
            self.assertIn(b"gtk-application-prefer-dark-theme = false", content)

    def test_gtk_settings_reconciliation_still_rejects_conflicting_managed_values(self):
        appearance.set_mode("dark", runner=self.runner, root=ROOT)
        gtk3 = self.config / "gtk-3.0" / "settings.ini"
        data = gtk3.read_bytes()
        for key, value in appearance.BRAND_GTK_SETTINGS:
            data = appearance._merge_gtk_brand_setting(data, key, value)
        data = appearance._merge_gtk_brand_setting(
            data, "gtk-icon-theme-name", "Another-Icon-Theme"
        )
        gtk3.write_bytes(data)
        with self.assertRaises(appearance.AppearanceError):
            appearance.reconcile_managed_gtk_settings()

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

    def test_modified_waybar_stylesheet_does_not_block_gtk_or_other_theme_activation(self):
        first = appearance.set_mode("dark", runner=self.runner, root=ROOT)
        self.assertTrue(first["waybar_updated"])
        stylesheet = self.config / "waybar" / "style.css"
        user_style = stylesheet.read_bytes() + b"\\n/* user-owned Waybar adjustment */\\n#custom-user-adjustment { opacity: 0.91; }\\n"
        stylesheet.write_bytes(user_style)

        result = appearance.set_mode("dark", runner=self.runner, root=ROOT)

        self.assertFalse(result["waybar_updated"])
        self.assertEqual(stylesheet.read_bytes(), user_style)
        self.assertEqual(self.values["gtk-theme"], "'Ouroboros-Obsidian'")
        self.assertEqual(self.values["color-scheme"], "'prefer-dark'")
        for version in ("gtk-3.0", "gtk-4.0"):
            settings = (self.config / version / "settings.ini").read_text(encoding="utf-8")
            self.assertIn("gtk-theme-name = Ouroboros-Obsidian", settings)
            self.assertIn("gtk-application-prefer-dark-theme = true", settings)
        self.assertEqual(appearance.get_mode(runner=self.runner), "dark")

    def test_saved_waybar_theme_and_typography_survive_global_appearance_changes(self):
        waybar_root = self.config / "waybar"
        waybar_root.mkdir(parents=True)
        state_root = self.config / "arch-hyprland-desktop"
        state_root.mkdir(parents=True)
        preferences = waybar.default_preferences()
        preferences.update({"theme": "dark", "font_family": "DejaVu Sans", "font_size": 17})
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
        self.assertIn("rgba(12, 12, 12", stylesheet)
        self.assertIn('font-family: "DejaVu Sans", sans-serif;', stylesheet)
        self.assertIn("font-size: 17px;", stylesheet)

    def wallpaper_palette(self):
        return {
            "schema": 1,
            "source": "/home/test/Wallpapers/blue.png",
            "mode": "dark",
            "accent": "#285ec7",
            "secondary": "#7556b5",
            "surface_tint": "#101a33",
            "border": "#1c315a",
            "focus": "#285ec7",
            "foreground": "#edf1ff",
            "accent_foreground": "#ffffff",
            "fallback_used": False,
        }


    def test_image_derived_neutral_fallback_is_preserved_by_shared_appearance(self):
        palette = {
            "schema": 1,
            "source": "/home/test/Wallpapers/no-eligible-hue.png",
            "mode": "dark",
            "accent": "#a0a0a0",
            "secondary": "#a8a8a8",
            "fallback_used": True,
        }
        normalized = appearance._wallpaper_palette_for_mode(palette, "dark")
        self.assertEqual(normalized["accent"], "#a0a0a0")
        self.assertEqual(normalized["secondary"], "#a8a8a8")
        self.assertTrue(normalized["fallback_used"])
        self.assertFalse(appearance._eligible_accent(normalized["accent"]))

    def test_wallpaper_palette_updates_gtk_fuzzel_swaync_and_hyprland_without_changing_mode(self):
        palette = self.wallpaper_palette()
        before = dict(self.values)
        with patch.object(appearance.shutil, "which", return_value=None):
            result = appearance.apply_wallpaper_palette(palette, runner=self.runner, root=ROOT)
        self.assertEqual(self.values, before)
        self.assertEqual(result["mode"], "dark")
        self.assertEqual(result["palette"], "dark")
        self.assertFalse(result["hyprland_reloaded"])
        self.assertFalse(result["hyprland_updated_live"])
        gtk3 = self.config / "gtk-3.0" / "gtk.css"
        gtk4 = self.config / "gtk-4.0" / "gtk.css"
        swaync = self.config / "swaync" / "style.css"
        hypr = self.config / "hypr" / "arch-hyprland-desktop" / "palette.lua"
        fuzzel = self.config / "fuzzel" / "fuzzel.ini"
        kitty_config = self.config / "kitty" / "kitty.conf"
        kitty_palette = self.config / "kitty" / "arch-hyprland-accent.conf"
        for path in (gtk3, gtk4, swaync, hypr, fuzzel, kitty_config, kitty_palette):
            self.assertTrue(path.is_file(), str(path))
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        gtk_css = gtk4.read_text(encoding="utf-8")
        self.assertIn("@define-color accent_bg_color #285ec7;", gtk_css)
        self.assertIn("button.suggested-action", gtk_css)
        self.assertIn("prompt = 285ec7ff", fuzzel.read_text(encoding="utf-8"))
        fuzzel_config = configparser.ConfigParser()
        fuzzel_config.read(fuzzel, encoding="utf-8")
        self.assertEqual(fuzzel_config["main"]["icons-enabled"], "yes")
        self.assertEqual(fuzzel_config["main"]["icon-theme"], "Ouroboros-Arcana")
        self.assertIn('active_border = { colors = {"rgba(285ec7ff)"', hypr.read_text(encoding="utf-8"))
        self.assertIn(".notification", swaync.read_text(encoding="utf-8"))
        self.assertIn("include ./arch-hyprland-accent.conf", kitty_config.read_text(encoding="utf-8"))
        self.assertIn("cursor #285ec7", kitty_palette.read_text(encoding="utf-8"))
        self.assertIn("active_tab_background #285ec7", kitty_palette.read_text(encoding="utf-8"))


    def test_live_wallpaper_accent_uses_lua_eval_without_compositor_reload(self):
        palette = self.wallpaper_palette()
        def runner(argv, **kwargs):
            if argv and argv[0] == "/usr/bin/hyprctl":
                self.runner_calls.append(argv)
                return subprocess.CompletedProcess(argv, 0, stdout="ok", stderr="")
            return self.runner(argv, **kwargs)

        with patch.dict(os.environ, {"HYPRLAND_INSTANCE_SIGNATURE": "test-instance"}, clear=False):
            with patch.object(appearance.shutil, "which", return_value="/usr/bin/hyprctl"):
                result = appearance.apply_wallpaper_palette(
                    palette, runner=runner, root=ROOT
                )

        self.assertTrue(result["hyprland_updated_live"])
        self.assertFalse(result["hyprland_reloaded"])
        commands = [call for call in self.runner_calls if call and call[0] == "/usr/bin/hyprctl"]
        self.assertEqual(len(commands), 1)
        self.assertEqual(commands[0][1], "eval")
        self.assertIn("hl.config", commands[0][2])
        self.assertIn("active_border", commands[0][2])
        self.assertNotIn("reload", commands[0])


    def test_failed_live_hyprland_update_is_retried_for_the_same_palette(self):
        palette = self.wallpaper_palette()
        live_calls = []

        def runner(argv, **kwargs):
            if argv and argv[0] == "/usr/bin/hyprctl":
                live_calls.append(argv)
                if len(live_calls) == 1:
                    return subprocess.CompletedProcess(argv, 1, stdout="", stderr="temporary socket error")
                return subprocess.CompletedProcess(argv, 0, stdout="ok", stderr="")
            return self.runner(argv, **kwargs)

        with patch.dict(os.environ, {"HYPRLAND_INSTANCE_SIGNATURE": "test-instance"}, clear=False):
            with patch.object(appearance.shutil, "which", return_value="/usr/bin/hyprctl"):
                first = appearance.apply_wallpaper_palette(palette, runner=runner, root=ROOT)
                second = appearance.apply_wallpaper_palette(palette, runner=runner, root=ROOT)

        self.assertIn("temporary socket error", first["hyprland_update_error"])
        self.assertFalse(first["hyprland_updated_live"])
        self.assertTrue(second["hyprland_updated_live"])
        self.assertEqual(second["hyprland_update_error"], "")
        self.assertEqual(len(live_calls), 2)

    def test_same_wallpaper_accent_does_not_reload_unchanged_services(self):
        palette = self.wallpaper_palette()
        with patch.object(appearance.shutil, "which", return_value=None):
            with patch.object(appearance, "_reload_swaync", return_value=True) as reload_swaync:
                first = appearance.apply_wallpaper_palette(palette, runner=self.runner, root=ROOT)
                second = appearance.apply_wallpaper_palette(palette, runner=self.runner, root=ROOT)
        self.assertTrue(first["swaync_reloaded"])
        self.assertFalse(second["swaync_reloaded"])
        reload_swaync.assert_called_once()

    def test_wallpaper_palette_rejects_prohibited_hues_and_rolls_back_partial_outputs(self):
        palette = self.wallpaper_palette()
        palette["accent"] = "#e0a020"
        palette["secondary"] = "#c06020"
        normalized = appearance._wallpaper_palette_for_mode(palette, "dark")
        self.assertTrue(normalized["fallback_used"])
        accent = appearance._hex_rgb(normalized["accent"])
        secondary = appearance._hex_rgb(normalized["secondary"])
        self.assertEqual(accent[0], accent[1])
        self.assertEqual(accent[1], accent[2])
        self.assertEqual(secondary[0], secondary[1])
        self.assertEqual(secondary[1], secondary[2])
        self.assertNotEqual(normalized["accent"], "#7567d6")
        self.assertNotEqual(normalized["secondary"], "#4f78c9")

        existing = self.config / "gtk-4.0" / "gtk.css"
        existing.parent.mkdir(parents=True)
        existing.write_text("/* user's original CSS */\n", encoding="utf-8")
        with patch.object(appearance.shutil, "which", return_value=None), patch.object(
            appearance, "_write_qt_palette", side_effect=appearance.AppearanceError("simulated Qt failure")
        ):
            with self.assertRaises(appearance.AppearanceError):
                appearance.apply_wallpaper_palette(self.wallpaper_palette(), runner=self.runner, root=ROOT)
        self.assertEqual(existing.read_text(encoding="utf-8"), "/* user's original CSS */\n")
        self.assertFalse((self.config / "swaync" / "style.css").exists())

    def test_wallpaper_palette_managed_css_preserves_user_rules_and_replaces_only_generated_block(self):
        path = self.config / "gtk-4.0" / "gtk.css"
        path.parent.mkdir(parents=True)
        path.write_text("/* hand-written rule */\nbutton { padding: 4px; }\n", encoding="utf-8")
        state = {"files": {"gtk4_css": {"exists": True, "content": "", "mode": 0o600, "last_written_sha256": ""}}}
        palette = appearance._wallpaper_palette_for_mode(self.wallpaper_palette(), "dark")
        appearance._managed_css(path, "gtk4_css", appearance._gtk_accent_css(palette), state)
        first = path.read_text(encoding="utf-8")
        self.assertIn("/* hand-written rule */", first)
        self.assertIn("padding: 4px", first)
        replacement = dict(palette, accent="#b52c20")
        appearance._managed_css(path, "gtk4_css", appearance._gtk_accent_css(replacement), state)
        second = path.read_text(encoding="utf-8")
        self.assertIn("#b52c20", second)
        self.assertNotIn("#285ec7", second)
        self.assertEqual(second.count("BEGIN ARCH HYPRLAND GTK4_CSS WALLPAPER ACCENTS"), 1)

    def test_qt_palette_roles_use_wallpaper_accent_pair(self):
        state = {"files": {"qt6": {"exists": False, "content": "", "mode": 0o600, "last_written_sha256": ""}}}
        palette = appearance._wallpaper_palette_for_mode(self.wallpaper_palette(), "dark")
        with patch.object(appearance.shutil, "which", return_value="/usr/bin/qt6ct"):
            self.assertTrue(appearance._write_qt_palette("6", "dark", ROOT, "dark", state, palette))
        generated = self.state / "arch-hyprland-desktop" / "generated" / "qt6ct" / "arch-hyprland.conf"
        parser = __import__("configparser").ConfigParser(interpolation=None)
        parser.read(generated, encoding="utf-8")
        roles = parser["ColorScheme"]["active_colors"].split(", ")
        self.assertEqual(roles[12], "#ff285ec7")
        self.assertEqual(roles[20], "#ff285ec7")
        self.assertEqual(roles[14], "#ff7556b5")
        self.assertEqual(len(roles), 22)
        self.assertEqual(roles[21], "#ff285ec7")

    def test_kitty_accent_block_preserves_user_options_and_replaces_only_managed_include(self):
        path = self.config / "kitty" / "kitty.conf"
        path.parent.mkdir(parents=True)
        path.write_text("font_size 13\nbackground #101010\n", encoding="utf-8")
        palette = appearance._wallpaper_palette_for_mode(self.wallpaper_palette(), "dark")
        state = {"files": {
            "kitty_config": {"exists": True, "content": "", "mode": 0o600, "last_written_sha256": ""},
            "kitty_accent": {"exists": False, "content": "", "mode": 0o600, "last_written_sha256": ""},
        }}
        appearance._write_kitty_accent(palette, state)
        first = path.read_text(encoding="utf-8")
        self.assertIn("font_size 13", first)
        self.assertIn("background #101010", first)
        self.assertEqual(first.count("include ./arch-hyprland-accent.conf"), 1)
        replacement = dict(palette, accent="#b52c20")
        appearance._write_kitty_accent(replacement, state)
        second = path.read_text(encoding="utf-8")
        self.assertEqual(second.count("include ./arch-hyprland-accent.conf"), 1)
        generated = (self.config / "kitty" / "arch-hyprland-accent.conf").read_text(encoding="utf-8")
        self.assertIn("cursor #b52c20", generated)
        self.assertNotIn("cursor #285ec7", generated)

    def test_appearance_state_is_private(self):
        appearance.set_mode("dark", runner=self.runner, root=ROOT)
        state_file = self.state / "arch-hyprland-desktop" / "appearance.json"
        self.assertTrue(state_file.is_file())
        self.assertEqual(state_file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(state_file.read_text())["mode"], "dark")

    def test_non_dark_modes_are_rejected(self):
        for mode in ("light", "system", "sepia"):
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                appearance.set_mode(mode, runner=self.runner, root=ROOT)

    def test_config_home_outside_user_home_is_refused(self):
        with patch.dict(os.environ, {"XDG_CONFIG_HOME": "/mnt/storage/forbidden"}):
            with self.assertRaises(appearance.AppearanceError):
                appearance._config_home()


    def test_qt_wallpaper_refresh_preserves_unrelated_user_configuration_changes(self):
        import hashlib

        qt_root = self.config / "qt5ct"
        qt_root.mkdir(parents=True)
        config_file = qt_root / "qt5ct.conf"
        palette_path = (
            self.state / "arch-hyprland-desktop" / "generated"
            / "qt5ct" / "arch-hyprland.conf"
        )
        original = (
            "[Appearance]\n"
            f"color_scheme_path={palette_path}\n"
            "custom_palette=true\n"
            "style=Fusion\n"
            "\n[Interface]\n"
            "icon_size=24\n"
        ).encode("utf-8")
        config_file.write_bytes(original)
        # Simulate a user changing Qt style and interface preferences after
        # Ouroboros configured the generated palette reference.
        customized = original.replace(b"style=Fusion", b"style=Breeze").replace(
            b"icon_size=24", b"icon_size=32"
        )
        config_file.write_bytes(customized)
        state = {
            "files": {
                "qt5": {
                    "exists": True,
                    "content": "",
                    "mode": 0o600,
                    "last_written_sha256": hashlib.sha256(original).hexdigest(),
                    "palette_path": str(palette_path),
                }
            }
        }

        with patch.object(appearance.shutil, "which", return_value="/usr/bin/qt5ct"):
            updated = appearance._write_qt_palette(
                "5", "dark", ROOT, "dark", state, self.wallpaper_palette()
            )

        self.assertTrue(updated)
        self.assertEqual(config_file.read_bytes(), customized)
        self.assertEqual(
            state["files"]["qt5"]["last_written_sha256"],
            hashlib.sha256(original).hexdigest(),
        )
        self.assertEqual(state["files"]["qt5"]["palette_path"], str(palette_path))
        generated = palette_path.read_text(encoding="utf-8")
        self.assertIn("#ff285ec7", generated)
        self.assertIn("icon_size=32", config_file.read_text(encoding="utf-8"))

    def test_qt_wallpaper_refresh_skips_when_user_changes_the_managed_palette_reference(self):
        import hashlib

        qt_root = self.config / "qt5ct"
        qt_root.mkdir(parents=True)
        config_file = qt_root / "qt5ct.conf"
        palette_path = (
            self.state / "arch-hyprland-desktop" / "generated"
            / "qt5ct" / "arch-hyprland.conf"
        )
        original = (
            "[Appearance]\n"
            f"color_scheme_path={palette_path}\n"
            "custom_palette=true\n"
            "style=Fusion\n"
        ).encode("utf-8")
        config_file.write_bytes(original)
        customized = original.replace(
            str(palette_path).encode("utf-8"),
            b"/home/test/.config/qt5ct/my-own-palette.conf",
        )
        config_file.write_bytes(customized)
        state = {
            "files": {
                "qt5": {
                    "exists": True,
                    "content": "",
                    "mode": 0o600,
                    "last_written_sha256": hashlib.sha256(original).hexdigest(),
                    "palette_path": str(palette_path),
                }
            }
        }

        with patch.object(appearance.shutil, "which", return_value="/usr/bin/qt5ct"):
            updated = appearance._write_qt_palette(
                "5", "dark", ROOT, "dark", state, self.wallpaper_palette()
            )

        self.assertFalse(updated)
        self.assertEqual(config_file.read_bytes(), customized)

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
