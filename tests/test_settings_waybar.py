from pathlib import Path
import json
import os
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from settings import waybar  # noqa: E402


FONTS = ("Noto Sans", "DejaVu Sans")
NERD_FONT = "Symbols Nerd Font"


class WaybarSettingsTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.home = Path(self.temporary.name) / "home"
        self.home.mkdir()
        self.config_home = self.home / ".config"
        self.waybar_home = self.config_home / "waybar"
        self.waybar_home.mkdir(parents=True)
        self.config_path = self.waybar_home / "config.jsonc"
        self.style_path = self.waybar_home / "style.css"
        self.config_path.write_bytes((ROOT / "config/waybar/config.jsonc").read_bytes())
        self.style_path.write_text("/* user stylesheet */\n", encoding="utf-8")
        (self.waybar_home / "style-light.css").write_bytes((ROOT / "config/waybar/themes/light.css").read_bytes())
        (self.waybar_home / "style-dark.css").write_bytes((ROOT / "config/waybar/themes/dark.css").read_bytes())
        self.env = patch.dict(os.environ, {
            "HOME": str(self.home),
            "XDG_CONFIG_HOME": str(self.config_home),
        })
        self.env.start()
        self.addCleanup(self.env.stop)

    def tearDown(self):
        self.temporary.cleanup()

    def preferences(self, **updates):
        values = waybar.default_preferences()
        values.update({
            "theme": "dark",
            "font_family": "DejaVu Sans",
        })
        values.update(updates)
        return values

    def apply(self, preferences):
        with patch.object(waybar.os, "geteuid", return_value=1000), patch.object(
            waybar, "request_reload", return_value=True
        ):
            return waybar.apply_settings(
                preferences,
                root=ROOT,
                home=self.home,
                fonts=FONTS,
                nerd_font=NERD_FONT,
            )

    def test_default_preferences_are_bounded_and_safe(self):
        value = waybar.normalize_preferences(
            waybar.default_preferences(), fonts=FONTS, nerd_font=NERD_FONT
        )
        self.assertEqual(value["position"], "top")
        self.assertEqual(value["theme"], "system")
        self.assertEqual(value["font_family"], "Noto Sans")
        self.assertEqual(value["module_positions"]["workspaces"], "left")
        self.assertEqual(value["module_positions"]["clock"], "center")
        self.assertEqual(value["module_positions"]["audio"], "right")
        self.assertEqual(value["clock_format"], "standard_24")
        self.assertEqual(value["module_padding"], 10)
        self.assertEqual(value["corner_radius"], 8)
        self.assertEqual(value["surface_style"], "capsule")
        self.assertEqual(value["module_order"], "project")
        self.assertEqual(value["module_sequence"], list(waybar.MODULE_ORDER_PRESETS["project"]))

    def test_extended_desktop_module_catalog_is_available(self):
        expected = {
            "launcher", "workspaces", "window", "clock", "media", "cpu", "memory",
            "temperature", "disk", "network", "bluetooth", "audio", "notifications",
            "language", "idle", "updates", "tray",
        }
        self.assertEqual(set(waybar.MODULE_KEYS), expected)
        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        listed = set(config["modules-left"] + config["modules-center"] + config["modules-right"])
        self.assertTrue(set(waybar.MODULE_IDS.values()).issubset(listed))
        self.assertEqual(config["disk"]["path"], "/")
        self.assertEqual(config["tray"]["icon-size"], 40)
        self.assertNotIn("/mnt/storage", json.dumps(config))

    def test_rejects_arbitrary_values_and_out_of_range_numbers(self):
        value = self.preferences()
        value["position"] = "exec"
        with self.assertRaises(waybar.WaybarSettingsError):
            waybar.normalize_preferences(value, fonts=FONTS, nerd_font=NERD_FONT)
        value = self.preferences(font_size=72)
        with self.assertRaises(waybar.WaybarSettingsError):
            waybar.normalize_preferences(value, fonts=FONTS, nerd_font=NERD_FONT)
        for key, invalid in (("module_padding", 25), ("corner_radius", -1)):
            value = self.preferences(**{key: invalid})
            with self.subTest(key=key):
                with self.assertRaises(waybar.WaybarSettingsError):
                    waybar.normalize_preferences(value, fonts=FONTS, nerd_font=NERD_FONT)
        value = self.preferences(surface_style="neon")
        with self.assertRaises(waybar.WaybarSettingsError):
            waybar.normalize_preferences(value, fonts=FONTS, nerd_font=NERD_FONT)
        value = self.preferences(module_order="exec /tmp/no")
        with self.assertRaises(waybar.WaybarSettingsError):
            waybar.normalize_preferences(value, fonts=FONTS, nerd_font=NERD_FONT)
        value = self.preferences(extra_command="touch /tmp/not-allowed")
        with self.assertRaises(waybar.WaybarSettingsError):
            waybar.normalize_preferences(value, fonts=FONTS, nerd_font=NERD_FONT)

    def test_nerd_icons_require_an_installed_symbols_font(self):
        value = self.preferences(icon_style="nerd")
        with self.assertRaises(waybar.WaybarSettingsError):
            waybar.normalize_preferences(value, fonts=FONTS, nerd_font=None)
        normalized = waybar.normalize_preferences(value, fonts=FONTS, nerd_font=NERD_FONT)
        self.assertEqual(normalized["icon_style"], "nerd")

    def test_left_position_uses_width_instead_of_height(self):
        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        result = waybar._update_config(config, self.preferences(position="left", thickness=40))
        self.assertEqual(result["position"], "left")
        self.assertEqual(result["width"], 56)
        self.assertNotIn("height", result)

    def test_bottom_position_uses_height_instead_of_width(self):
        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        config["width"] = 1600
        result = waybar._update_config(config, self.preferences(position="bottom", thickness=42))
        self.assertEqual(result["position"], "bottom")
        self.assertEqual(result["height"], 56)
        self.assertNotIn("width", result)

    def test_modules_can_be_repositioned_or_hidden_without_losing_custom_modules(self):
        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        config["custom/example"] = {"format": "Custom module"}
        config["modules-right"].append("custom/example")
        positions = dict(waybar.default_preferences()["module_positions"])
        positions.update({
            "cpu": "hidden",
            "memory": "left",
            "audio": "center",
            "tray": "hidden",
        })
        result = waybar._update_config(config, self.preferences(module_positions=positions))
        self.assertIn("hyprland/workspaces", result["modules-left"])
        self.assertIn("memory", result["modules-left"])
        self.assertIn("clock", result["modules-center"])
        self.assertIn("custom/audio", result["modules-center"])
        self.assertNotIn("cpu", result["modules-right"])
        self.assertNotIn("tray", result["modules-right"])
        self.assertIn("custom/example", result["modules-right"])
        self.assertEqual(result["custom/example"]["format"], "Custom module")

    def test_module_placement_reconciles_managed_entries_from_all_original_zones(self):
        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        config["modules-left"].append("cpu")
        config["modules-right"].remove("cpu")
        positions = dict(waybar.default_preferences()["module_positions"])
        positions["cpu"] = "center"
        positions["clock"] = "right"
        result = waybar._update_config(config, self.preferences(module_positions=positions))
        self.assertIn("cpu", result["modules-center"])
        self.assertIn("hyprland/workspaces", result["modules-left"])
        self.assertIn("clock", result["modules-right"])
        self.assertIn("memory", result["modules-right"])
        self.assertIn("custom/audio", result["modules-right"])

    def test_order_profiles_reorder_managed_modules_without_moving_custom_modules(self):
        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        config["custom/example"] = {"format": "Custom module"}
        config["modules-right"].append("custom/example")
        positions = dict(waybar.default_preferences()["module_positions"])
        for profile in ("audio_first", "metrics_first"):
            rendered = waybar._update_config(
                config, self.preferences(
                    module_positions=positions,
                    module_order=profile,
                    module_sequence=list(waybar.MODULE_ORDER_PRESETS[profile]),
                )
            )
            expected = [
                waybar.MODULE_IDS[key]
                for key in waybar.MODULE_ORDER_PRESETS[profile]
                if positions[key] == "right"
            ] + ["custom/example"]
            self.assertEqual(rendered["modules-right"], expected)

    def test_layout_presets_are_curated_and_preserve_non_layout_preferences(self):
        original = self.preferences(theme="dark", font_family="DejaVu Sans", font_size=17, clock_format="long_24")
        compact = waybar.apply_layout_preset("compact", original)
        self.assertEqual(compact["thickness"], 56)
        self.assertEqual(compact["module_order"], "audio_first")
        self.assertEqual(compact["module_sequence"], list(waybar.MODULE_ORDER_PRESETS["audio_first"]))
        self.assertEqual(compact["module_positions"]["cpu"], "hidden")
        self.assertEqual(compact["module_positions"]["memory"], "hidden")
        self.assertEqual(compact["theme"], "dark")
        self.assertEqual(compact["font_family"], "DejaVu Sans")
        self.assertEqual(compact["font_size"], 17)
        self.assertEqual(compact["clock_format"], "long_24")
        with self.assertRaises(waybar.WaybarSettingsError):
            waybar.apply_layout_preset("shell", original)

    def test_named_order_profile_requires_its_matching_sequence(self):
        sequence = list(waybar.MODULE_ORDER_PRESETS["project"])
        with self.assertRaises(waybar.WaybarSettingsError):
            waybar.normalize_preferences(
                self.preferences(module_order="audio_first", module_sequence=sequence),
                fonts=FONTS,
                nerd_font=NERD_FONT,
            )

    def test_custom_module_order_is_rendered_within_each_group(self):
        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        config["custom/example"] = {"format": "Safe status"}
        config["modules-right"].append("custom/example")
        sequence = list(waybar.MODULE_ORDER_PRESETS["project"])
        sequence.remove("audio")
        sequence.insert(sequence.index("memory"), "audio")
        result = waybar._update_config(
            config,
            self.preferences(module_order="custom", module_sequence=sequence),
        )
        expected_right = [
            waybar.MODULE_IDS[key] for key in sequence
            if waybar.default_preferences()["module_positions"][key] == "right"
        ] + ["custom/example"]
        self.assertEqual(result["modules-right"], expected_right)
        self.assertEqual(result["modules-left"], ["custom/launcher", "custom/power-menu", "hyprland/workspaces", "hyprland/window"])
        self.assertEqual(result["modules-center"], ["clock", "mpris"])

    def test_manual_module_reorder_stays_inside_its_current_group(self):
        preferences = waybar.default_preferences()
        moved = waybar.move_module(
            preferences["module_sequence"],
            preferences["module_positions"],
            "audio",
            -1,
        )
        expected = list(preferences["module_sequence"])
        index = expected.index("audio")
        expected[index - 1], expected[index] = expected[index], expected[index - 1]
        self.assertEqual(moved, expected)
        unchanged = waybar.move_module(moved, preferences["module_positions"], "launcher", -1)
        self.assertEqual(unchanged, moved)
        hidden = dict(preferences["module_positions"], cpu="hidden")
        with self.assertRaises(waybar.WaybarSettingsError):
            waybar.move_module(moved, hidden, "cpu", -1)
        with self.assertRaises(waybar.WaybarSettingsError):
            waybar.move_module(moved, preferences["module_positions"], "audio", 0)
        malformed = list(moved)
        malformed[-1] = {"bad": "entry"}
        with self.assertRaises(waybar.WaybarSettingsError):
            waybar.move_module(malformed, preferences["module_positions"], "audio", 1)

    def test_invalid_manual_module_sequences_are_rejected(self):
        sequences = (
            ["workspaces", "clock", "cpu", "memory", "audio", "audio"],
            ["workspaces", "clock", "cpu", "memory", "audio"],
            ["workspaces", "clock", "cpu", "memory", "audio", "unknown"],
            ["workspaces", "clock", "cpu", "memory", "audio", {"bad": "entry"}],
        )
        for sequence in sequences:
            with self.subTest(sequence=sequence):
                with self.assertRaises(waybar.WaybarSettingsError):
                    waybar.normalize_preferences(
                        self.preferences(module_sequence=sequence),
                        fonts=FONTS,
                        nerd_font=NERD_FONT,
                    )

    def test_schema_four_preferences_migrate_existing_order_profile(self):
        state_dir = self.config_home / "arch-hyprland-desktop"
        state_dir.mkdir(parents=True, exist_ok=True)
        legacy = self.preferences(module_order="metrics_first")
        legacy.pop("module_sequence")
        (state_dir / "waybar.json").write_text(
            json.dumps({"schema": 4, **legacy}), encoding="utf-8"
        )
        loaded = waybar.load_preferences(home=self.home, fonts=FONTS, nerd_font=NERD_FONT)
        self.assertEqual(loaded["module_sequence"], list(waybar.MODULE_ORDER_PRESETS["metrics_first"]))

    def test_clock_format_uses_only_curated_format_strings(self):
        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        result = waybar._update_config(config, self.preferences(clock_format="standard_12"))
        self.assertEqual(result["clock"]["format"], "{:%a %d %b  %I:%M %p}")
        result = waybar._update_config(config, self.preferences(clock_format="compact_24"))
        self.assertEqual(result["clock"]["format"], "{:%H:%M}")
        with self.assertRaises(waybar.WaybarSettingsError):
            waybar.normalize_preferences(
                self.preferences(clock_format="%H:%M; touch /tmp/no"),
                fonts=FONTS, nerd_font=NERD_FONT,
            )

    def test_required_modules_cannot_be_hidden_or_given_an_invalid_zone(self):
        positions = dict(waybar.default_preferences()["module_positions"])
        positions["audio"] = "hidden"
        with self.assertRaises(waybar.WaybarSettingsError):
            waybar.normalize_preferences(
                self.preferences(module_positions=positions),
                fonts=FONTS, nerd_font=NERD_FONT,
            )
        positions["audio"] = "sideways"
        with self.assertRaises(waybar.WaybarSettingsError):
            waybar.normalize_preferences(
                self.preferences(module_positions=positions),
                fonts=FONTS, nerd_font=NERD_FONT,
            )

    def test_config_renderer_refuses_invalid_module_placement_mapping(self):
        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        for invalid in (
            {"workspaces": "hidden"},
            {"workspaces": "left", "clock": "center"},
        ):
            preferences = self.preferences()
            preferences["module_positions"] = invalid
            with self.assertRaises(waybar.WaybarSettingsError):
                waybar._update_config(config, preferences)

    def test_duplicate_optional_module_is_rejected_without_rewriting(self):
        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        config["modules-left"].append("cpu")
        with self.assertRaises(waybar.WaybarSettingsError):
            waybar._update_config(config, self.preferences())

    def test_required_workspaces_clock_and_audio_modules_cannot_be_removed(self):
        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        config["modules-right"].remove("custom/audio")
        with self.assertRaises(waybar.WaybarSettingsError):
            waybar._update_config(config, self.preferences())

    def test_theme_system_follows_global_palette_mode(self):
        with patch.object(waybar.appearance, "get_mode", return_value="system"), patch.object(
            waybar.appearance, "get_portal_color_scheme", return_value=2
        ):
            self.assertEqual(waybar._resolved_theme("system"), "light")
        with patch.object(waybar.appearance, "get_mode", return_value="dark"):
            self.assertEqual(waybar._resolved_theme("system"), "dark")

    def test_style_renderer_changes_only_curated_typography_and_icon_family(self):
        prefs = self.preferences(
            font_family="DejaVu Sans", font_size=17, icon_style="nerd",
            module_padding=14, corner_radius=4,
        )
        css = waybar.render_style(prefs, "dark", ROOT, NERD_FONT).decode("utf-8")
        self.assertIn('font-family: "DejaVu Sans", sans-serif;', css)
        self.assertIn("font-size: 17px;", css)
        self.assertIn('#cpu, #memory { font-family: "Symbols Nerd Font"', css)
        self.assertIn("padding-left: 14px;", css)
        self.assertIn("border-radius: 4px;", css)
        self.assertNotIn("#ffb000", css)

    def test_surface_style_gallery_uses_neutral_surfaces_and_never_sets_accent_hues(self):
        expected = {
            "capsule": "",
            "minimal": "Minimal neutral Waybar surfaces",
            "flat": "Flat neutral Waybar surfaces",
            "translucent": "Translucent neutral Waybar panel and module surfaces",
        }
        for style, marker in expected.items():
            with self.subTest(style=style):
                css = waybar.render_style(self.preferences(surface_style=style), "dark", ROOT).decode("utf-8")
                if marker:
                    self.assertIn(marker, css)
                self.assertNotIn("#ffff00", css.lower())
                self.assertNotIn("#ffa500", css.lower())
                self.assertNotIn("#a52a2a", css.lower())
        for theme in ("light", "dark"):
            for style in waybar.SURFACE_STYLES:
                with self.subTest(theme=theme, style=style):
                    css = waybar._surface_style_css(style, theme)
                    self.assertNotRegex(css.lower(), r"#[0-9a-f]{6}")
                    for prohibited in ("yellow", "orange", "brown"):
                        self.assertNotIn(prohibited, css.lower())
        with self.assertRaises(waybar.WaybarSettingsError):
            waybar._surface_style_css("neon", "dark")

    def test_translucent_style_sets_real_alpha_on_waybar_panel_and_modules(self):
        dark = waybar._surface_style_css("translucent", "dark")
        light = waybar._surface_style_css("translucent", "light")
        self.assertIn("window#waybar", dark)
        self.assertIn("background-color: rgba(12, 12, 12, 0.48)", dark)
        self.assertIn("background-color: rgba(246, 246, 246, 0.62)", light)
        self.assertIn("background: transparent;", dark)
        self.assertIn("rgba(255, 255, 255, 0.16)", dark)
        self.assertIn("rgba(255, 255, 255, 0.68)", light)
        self.assertNotIn("opacity:", dark)
        self.assertNotIn("opacity:", light)

    def test_schema_seven_preferences_migrate_updates_without_losing_saved_layout(self):
        state_dir = self.config_home / "arch-hyprland-desktop"
        state_dir.mkdir(parents=True, exist_ok=True)
        legacy = waybar.default_preferences()
        legacy["module_sequence"] = [key for key in legacy["module_sequence"] if key != "updates"]
        legacy["module_positions"].pop("updates")
        legacy["module_positions"]["network"] = "left"
        legacy["module_positions"]["cpu"] = "hidden"
        legacy["module_order"] = "custom"
        (state_dir / "waybar.json").write_text(
            json.dumps({"schema": 7, **legacy}), encoding="utf-8"
        )
        migrated = waybar.load_preferences(
            home=self.home, fonts=FONTS, nerd_font=NERD_FONT
        )
        self.assertIn("updates", migrated["module_sequence"])
        self.assertEqual(migrated["module_positions"]["updates"], "right")
        self.assertEqual(migrated["module_positions"]["network"], "left")
        self.assertEqual(migrated["module_positions"]["cpu"], "hidden")
        self.assertEqual(migrated["module_order"], "custom")

    def test_schema_six_preferences_migrate_to_schema_seven_capsule_style(self):
        state_dir = self.config_home / "arch-hyprland-desktop"
        state_dir.mkdir(parents=True, exist_ok=True)
        legacy = self.preferences(font_size=17)
        legacy.pop("surface_style")
        (state_dir / "waybar.json").write_text(
            json.dumps({"schema": 6, **legacy}), encoding="utf-8"
        )
        loaded = waybar.load_preferences(home=self.home, fonts=FONTS, nerd_font=NERD_FONT)
        self.assertEqual(loaded["font_size"], 17)
        self.assertEqual(loaded["surface_style"], "capsule")

    def test_apply_preserves_unmanaged_config_and_creates_dated_backups(self):
        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        config["custom/example"] = {"format": "Safe status"}
        config["modules-right"].append("custom/example")
        self.config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")
        original_style = self.style_path.read_text(encoding="utf-8")
        result = self.apply(self.preferences(
            position="bottom",
            thickness=56,
            spacing=5,
            font_size=15,
            module_padding=12,
            corner_radius=6,
            surface_style="flat",
            module_positions={
                **waybar.default_preferences()["module_positions"],
                "cpu": "hidden",
                "tray": "hidden",
            },
            clock_format="compact_24",
        ))
        saved = json.loads(self.config_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["position"], "bottom")
        self.assertEqual(saved["height"], 56)
        self.assertEqual(saved["spacing"], 5)
        self.assertEqual(saved["on-sigusr2"], "reload")
        expected_positions = {
            **waybar.default_preferences()["module_positions"],
            "cpu": "hidden",
            "tray": "hidden",
        }
        expected_right = [
            waybar.MODULE_IDS[key] for key in waybar.MODULE_ORDER_PRESETS["project"]
            if expected_positions[key] == "right"
        ] + ["custom/example"]
        self.assertEqual(saved["modules-right"], expected_right)
        self.assertEqual(saved["modules-left"], ["custom/launcher", "custom/power-menu", "hyprland/workspaces", "hyprland/window"])
        self.assertEqual(saved["modules-center"], ["clock", "mpris"])
        self.assertEqual(saved["clock"]["format"], "{:%H:%M}")
        self.assertEqual(saved["custom/example"]["format"], "Safe status")
        css = self.style_path.read_text(encoding="utf-8")
        self.assertIn('font-family: "DejaVu Sans", sans-serif;', css)
        self.assertIn("font-size: 15px;", css)
        state = self.config_home / "arch-hyprland-desktop" / "waybar.json"
        saved_state = json.loads(state.read_text(encoding="utf-8"))
        self.assertEqual(saved_state["schema"], 9)
        self.assertEqual(saved_state["surface_style"], "flat")
        self.assertEqual(saved_state["font_size"], 15)
        self.assertEqual(saved_state["clock_format"], "compact_24")
        self.assertEqual(saved_state["module_padding"], 12)
        self.assertEqual(saved_state["corner_radius"], 6)
        self.assertEqual(saved_state["module_order"], "project")
        self.assertEqual(saved_state["module_positions"]["cpu"], "hidden")
        self.assertEqual(stat.S_IMODE(state.stat().st_mode), 0o600)
        self.assertTrue(result["reloaded"])
        light_style = (self.waybar_home / "style-light.css").read_text(encoding="utf-8")
        dark_style = (self.waybar_home / "style-dark.css").read_text(encoding="utf-8")
        self.assertIn("rgba(12, 12, 12", light_style)
        self.assertIn("rgba(12, 12, 12", dark_style)
        self.assertIn("font-size: 15px;", light_style)
        self.assertIn("font-size: 15px;", dark_style)
        self.assertIn("padding-left: 12px;", light_style)
        self.assertIn("padding-left: 12px;", dark_style)
        self.assertIn("border-radius: 6px;", light_style)
        self.assertIn("border-radius: 6px;", dark_style)
        backups = list(self.waybar_home.glob("*.backup.*"))
        self.assertEqual(len(backups), 4)
        self.assertIn(original_style, [path.read_text(encoding="utf-8") for path in backups])

    def test_system_theme_falls_back_when_appearance_backends_are_unavailable(self):
        error = waybar.appearance.AppearanceError("GSettings is unavailable")
        with patch.object(waybar.appearance, "get_mode", side_effect=error), \
             patch.object(waybar.appearance, "get_portal_color_scheme", return_value=None):
            self.assertEqual(waybar._resolved_theme("system"), "dark")

    def test_system_theme_generates_both_palette_variants_and_active_fallback(self):
        preferences = self.preferences(theme="system", font_size=16)
        with patch.object(waybar, "_resolved_theme", return_value="dark"):
            with patch.object(waybar.os, "geteuid", return_value=1000), patch.object(
                waybar, "request_reload", return_value=True
            ):
                waybar.apply_settings(
                    preferences, root=ROOT, home=self.home,
                    fonts=FONTS, nerd_font=NERD_FONT,
                )
        active = self.style_path.read_text(encoding="utf-8")
        light = (self.waybar_home / "style-light.css").read_text(encoding="utf-8")
        dark = (self.waybar_home / "style-dark.css").read_text(encoding="utf-8")
        self.assertIn("rgba(12, 12, 12", active)
        self.assertIn("rgba(246, 246, 246", light)
        self.assertIn("rgba(12, 12, 12", dark)
        for stylesheet in (active, light, dark):
            self.assertIn("font-size: 16px;", stylesheet)

    def test_explicit_theme_overrides_both_system_variants_consistently(self):
        self.apply(self.preferences(theme="light"))
        light = (self.waybar_home / "style-light.css").read_bytes()
        dark = (self.waybar_home / "style-dark.css").read_bytes()
        self.assertEqual(light, dark)
        self.assertIn(b"rgba(246, 246, 246", light)

    def test_apply_side_position_persists_and_requests_reload(self):
        self.apply(self.preferences(position="right", thickness=56))
        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        self.assertEqual(config["position"], "right")
        self.assertEqual(config["width"], 56)
        self.assertNotIn("height", config)

    def test_apply_rejects_jsonc_comments_without_changing_user_files(self):
        self.config_path.write_text("// personal comment\n" + self.config_path.read_text(encoding="utf-8"), encoding="utf-8")
        before_style = self.style_path.read_bytes()
        with self.assertRaises(waybar.WaybarSettingsError):
            self.apply(self.preferences())
        self.assertTrue(self.config_path.read_text(encoding="utf-8").startswith("// personal comment"))
        self.assertEqual(self.style_path.read_bytes(), before_style)
        self.assertFalse((self.config_home / "arch-hyprland-desktop" / "waybar.json").exists())

    def test_symlinked_waybar_config_is_refused(self):
        target = self.home / "outside-config.json"
        target.write_text(self.config_path.read_text(encoding="utf-8"), encoding="utf-8")
        self.config_path.unlink()
        self.config_path.symlink_to(target)
        with self.assertRaises(waybar.WaybarSettingsError):
            self.apply(self.preferences())
        self.assertTrue(target.is_file())

    def test_config_home_outside_user_home_is_refused(self):
        with patch.dict(os.environ, {"XDG_CONFIG_HOME": "/mnt/storage/forbidden"}), patch.object(
            waybar.os, "geteuid", return_value=1000
        ):
            with self.assertRaises(waybar.WaybarSettingsError):
                waybar.apply_settings(
                    self.preferences(), root=ROOT, home=self.home,
                    fonts=FONTS, nerd_font=NERD_FONT, reload=False,
                )

    def test_failed_multi_file_publish_restores_already_replaced_content(self):
        first = self.waybar_home / "first.conf"
        second = self.waybar_home / "second.conf"
        first.write_text("first-original", encoding="utf-8")
        second.write_text("second-original", encoding="utf-8")
        real_replace = os.replace

        def fail_second(source, destination):
            if Path(destination) == second:
                raise OSError("simulated second-file replacement failure")
            return real_replace(source, destination)

        with patch.object(waybar.os, "replace", side_effect=fail_second):
            with self.assertRaises(OSError):
                waybar._publish(
                    {first: (b"first-new", 0o644), second: (b"second-new", 0o644)},
                    self.home,
                )
        self.assertEqual(first.read_text(encoding="utf-8"), "first-original")
        self.assertEqual(second.read_text(encoding="utf-8"), "second-original")

    def test_schema_one_preferences_migrate_to_module_positions_and_clock_defaults(self):
        state_dir = self.config_home / "arch-hyprland-desktop"
        state_dir.mkdir(parents=True)
        legacy = self.preferences()
        legacy.pop("module_positions")
        legacy.pop("clock_format")
        legacy["show_cpu"] = False
        legacy["show_memory"] = True
        legacy["show_tray"] = False
        (state_dir / "waybar.json").write_text(
            json.dumps({"schema": 1, **legacy}), encoding="utf-8"
        )
        loaded = waybar.load_preferences(home=self.home, fonts=FONTS, nerd_font=NERD_FONT)
        self.assertEqual(loaded["module_positions"]["cpu"], "hidden")
        self.assertEqual(loaded["module_positions"]["memory"], "right")
        self.assertEqual(loaded["module_positions"]["tray"], "hidden")
        self.assertEqual(loaded["clock_format"], "standard_24")
        self.assertEqual(loaded["module_padding"], 10)
        self.assertEqual(loaded["corner_radius"], 8)

    def test_schema_three_preferences_migrate_module_order_without_losing_layout(self):
        state_dir = self.config_home / "arch-hyprland-desktop"
        state_dir.mkdir(parents=True, exist_ok=True)
        legacy = self.preferences(font_size=18)
        legacy.pop("module_order")
        legacy.pop("module_sequence")
        (state_dir / "waybar.json").write_text(json.dumps({"schema": 3, **legacy}), encoding="utf-8")
        loaded = waybar.load_preferences(home=self.home, fonts=FONTS, nerd_font=NERD_FONT)
        self.assertEqual(loaded["font_size"], 18)
        self.assertEqual(loaded["module_order"], "project")
        self.assertEqual(loaded["module_sequence"], list(waybar.MODULE_ORDER_PRESETS["project"]))
        self.assertEqual(loaded["module_positions"]["clock"], "center")

    def test_wallpaper_accent_drives_all_waybar_highlights_in_both_modes(self):
        state_dir = self.config_home / "arch-hyprland-desktop"
        state_dir.mkdir(parents=True, exist_ok=True)
        palette = {
            "schema": 1,
            "source": "test-image",
            "mode": "dark",
            "accent": "#285ec7",
            "secondary": "#7556b5",
            "surface_tint": "#101a33",
            "border": "#1c315a",
            "focus": "#285ec7",
            "foreground": "#edf1ff",
            "fallback_used": False,
        }
        (state_dir / "wallpaper-palette.json").write_text(json.dumps(palette), encoding="utf-8")
        dark = waybar.render_style(self.preferences(), "dark", ROOT).decode("utf-8")
        light = waybar.render_style(self.preferences(), "light", ROOT).decode("utf-8")
        self.assertIn("Active wallpaper palette", dark)
        self.assertIn("Active wallpaper palette", light)
        self.assertIn("#custom-launcher", dark)
        self.assertIn("#workspaces button.focused", dark)
        self.assertIn("#custom-audio", dark)
        self.assertIn("border-bottom-color:", dark)
        self.assertIn("background: rgba(12, 12, 12", dark)
        self.assertIn("background: rgba(246, 246, 246", light)
        self.assertNotIn("#6257ad", dark)
        self.assertNotIn("#5147a8", light)

    def test_waybar_base_themes_are_monochrome_until_a_wallpaper_is_active(self):
        import re
        for filename in ("dark.css", "light.css"):
            css = (ROOT / "config" / "waybar" / "themes" / filename).read_text(encoding="utf-8")
            hex_colors = re.findall(r"#[0-9a-fA-F]{6}", css)
            self.assertTrue(hex_colors)
            for value in hex_colors:
                self.assertEqual(len({value[index:index + 2].lower() for index in (1, 3, 5)}), 1)
            self.assertIn("Wallpaper supplies all accent color", css)

    def test_neutral_wallpaper_fallback_is_accepted_and_still_drives_waybar(self):
        palette = {
            "schema": 1, "source": "monochrome-image", "mode": "dark",
            "accent": "#a0a0a0", "secondary": "#a8a8a8",
            "fallback_used": True,
        }
        css = waybar._wallpaper_palette_css(palette, "dark")
        self.assertIn("Active wallpaper palette", css)
        self.assertIn("#workspaces button.focused", css)
        self.assertNotEqual(css, "")

    def test_neutral_secondary_color_does_not_block_waybar_wallpaper_icons(self):
        palette = {
            "schema": 1, "mode": "dark", "accent": "#321b78",
            "secondary": "#777777", "fallback_used": False,
        }
        css = waybar._wallpaper_palette_css(palette, "dark")
        self.assertTrue(css)
        for selector in ("#custom-launcher", "#custom-power-menu", "#custom-updates", "#cpu", "#network", "#bluetooth", "#workspaces button"):
            self.assertIn(selector, css)

    def test_different_wallpaper_accents_produce_different_waybar_styles(self):
        first = {"schema": 1, "mode": "dark", "accent": "#285ec7", "secondary": "#7556b5"}
        second = {"schema": 1, "mode": "dark", "accent": "#c83250", "secondary": "#31a66b"}
        first_css = waybar._wallpaper_palette_css(first, "dark")
        second_css = waybar._wallpaper_palette_css(second, "dark")
        self.assertNotEqual(first_css, second_css)
        self.assertIn("border-color:", first_css)
        self.assertIn("border-color:", second_css)

    def test_every_waybar_module_uses_a_recolorable_arcana_svg_icon(self):
        css = waybar._arcana_waybar_icon_css(self.home)
        expected_selectors = {
            "#custom-launcher", "#custom-power-menu", "#workspaces button",
            "#window", "#mpris", "#cpu", "#memory", "#temperature", "#disk",
            "#network", "#bluetooth", "#custom-audio", "#custom-notifications",
            "#language", "#idle_inhibitor", "#custom-updates",
        }
        for selector in expected_selectors:
            with self.subTest(selector=selector):
                self.assertIn(selector + " {", css)
        for filename in waybar.WAYBAR_ARCANA_ICON_FILES.values():
            self.assertIn(filename, css)
            self.assertIn("file://", css)
        self.assertIn("ouroboros-waybar-workspace-active.svg", css)
        self.assertIn("ouroboros-waybar-workspace-idle.svg", css)
        self.assertIn("audio-volume-muted.svg", css)
        self.assertIn("network-offline.svg", css)
        self.assertIn("background-size: 48px 48px", css)
        self.assertIn("min-width: 50px; min-height: 50px", css)
        self.assertIn("background-size: 42px 42px", css)
        self.assertIn("min-width: 44px; min-height: 44px", css)
        self.assertIn("#workspaces { margin-top: 2px; margin-bottom: 2px;", css)

    def test_every_waybar_surface_style_keeps_the_arcana_icon_layer(self):
        for style in waybar.SURFACE_STYLES:
            rendered = waybar.render_style(
                self.preferences(surface_style=style),
                "dark", root=ROOT, nerd_font=NERD_FONT,
            ).decode("utf-8")
            self.assertIn("ouroboros-waybar-launcher.svg", rendered)
            self.assertIn("ouroboros-waybar-updates.svg", rendered)
            self.assertIn("#workspaces button.focused", rendered)
            self.assertIn("background-size: 48px 48px", rendered)
            self.assertIn("background-size: 42px 42px", rendered)

    def test_wallpaper_palette_uses_neutral_silver_for_prohibited_hues(self):
        palette = {
            "schema": 1, "mode": "dark", "accent": "#4a70cc",
            "secondary": "#7c62c8", "fallback_used": False,
        }
        self.assertTrue(waybar._wallpaper_palette_css(palette, "dark"))
        palette["accent"] = "#e0a020"
        palette["secondary"] = "#c37a27"
        css = waybar._wallpaper_palette_css(palette, "dark")
        self.assertIn("Active wallpaper palette", css)
        self.assertIn("#b0b0b0", css)
        self.assertIn("#cdcdcd", css)
        self.assertNotIn("#e0a020", css)
        self.assertNotIn("#c37a27", css)

    def test_rejected_warm_wallpaper_hues_do_not_remove_waybar_icon_art(self):
        warm_palette = {
            "schema": 1, "mode": "dark", "accent": "#e0a020",
            "secondary": "#c37a27", "fallback_used": False,
        }
        with patch.object(waybar, "load_wallpaper_palette", return_value=warm_palette):
            rendered = waybar.render_style(self.preferences(), "dark", ROOT).decode("utf-8")
        self.assertIn("ouroboros-waybar-launcher.svg", rendered)
        self.assertIn("ouroboros-waybar-updates.svg", rendered)
        self.assertIn("background-size: 48px 48px", rendered)
        self.assertIn("Active wallpaper palette", rendered)
        self.assertNotIn("#e0a020", rendered)
        self.assertNotIn("#c37a27", rendered)

    def test_wallpaper_palette_application_keeps_custom_css_and_reinstalls_arcana_icons(self):
        palette = {
            "schema": 1, "mode": "dark", "accent": "#285ec7",
            "secondary": "#7556b5", "fallback_used": False,
        }
        self.style_path.parent.mkdir(parents=True, exist_ok=True)
        self.style_path.write_text(
            "/* user custom CSS */\n#custom/example { color: white; }\n",
            encoding="utf-8",
        )
        with patch.object(waybar, "request_reload", return_value=True):
            self.assertTrue(waybar.apply_wallpaper_palette(palette, home=self.home))
        updated = self.style_path.read_text(encoding="utf-8")
        self.assertIn("/* user custom CSS */", updated)
        self.assertIn("#custom/example { color: white; }", updated)
        self.assertIn("ouroboros-waybar-launcher.svg", updated)
        self.assertIn("ouroboros-waybar-updates.svg", updated)
        self.assertIn("Active wallpaper palette", updated)

    def test_wallpaper_palette_replacement_preserves_user_css_after_managed_block(self):
        palette = {
            "schema": 1, "mode": "dark", "accent": "#285ec7",
            "secondary": "#7556b5", "fallback_used": False,
        }
        self.style_path.parent.mkdir(parents=True, exist_ok=True)
        self.style_path.write_text(
            "/* before */\n"
            "/* BEGIN ARCH HYPRLAND WALLPAPER PALETTE */\nold managed block\n"
            "/* END ARCH HYPRLAND WALLPAPER PALETTE */\n"
            "/* after: user-owned */\n#custom/example { padding: 7px; }\n",
            encoding="utf-8",
        )
        with patch.object(waybar, "request_reload", return_value=True):
            self.assertTrue(waybar.apply_wallpaper_palette(palette, home=self.home))
        updated = self.style_path.read_text(encoding="utf-8")
        self.assertIn("/* before */", updated)
        self.assertIn("/* after: user-owned */", updated)
        self.assertIn("#custom/example { padding: 7px; }", updated)
        self.assertNotIn("old managed block", updated)

    def test_incomplete_waybar_palette_marker_fails_without_overwriting_stylesheet(self):
        palette = {
            "schema": 1, "mode": "dark", "accent": "#285ec7",
            "secondary": "#7556b5", "fallback_used": False,
        }
        self.style_path.parent.mkdir(parents=True, exist_ok=True)
        original = "/* custom */\n/* BEGIN ARCH HYPRLAND WALLPAPER PALETTE */\npartial"
        self.style_path.write_text(original, encoding="utf-8")
        with self.assertRaises(waybar.WaybarSettingsError):
            waybar.apply_wallpaper_palette(palette, home=self.home, reload=False)
        self.assertEqual(self.style_path.read_text(encoding="utf-8"), original)

    def test_legacy_preferences_upgrade_to_readable_arcana_bar_geometry(self):
        state_dir = self.config_home / "arch-hyprland-desktop"
        state_dir.mkdir(parents=True, exist_ok=True)
        legacy = self.preferences(thickness=36)
        (state_dir / "waybar.json").write_text(
            json.dumps({"schema": 8, **legacy}), encoding="utf-8"
        )
        loaded = waybar.load_preferences(home=self.home, fonts=FONTS, nerd_font=NERD_FONT)
        self.assertEqual(loaded["thickness"], 56)

    def test_saved_preferences_load_and_corrupt_state_fails_closed(self):
        state_dir = self.config_home / "arch-hyprland-desktop"
        state_dir.mkdir(parents=True)
        state = {"schema": 2, **self.preferences(font_size=18)}
        state_file = state_dir / "waybar.json"
        state_file.write_text(json.dumps(state), encoding="utf-8")
        loaded = waybar.load_preferences(home=self.home, fonts=FONTS, nerd_font=NERD_FONT)
        self.assertEqual(loaded["font_size"], 18)
        self.assertEqual(loaded["module_positions"]["clock"], "center")
        self.assertEqual(loaded["module_padding"], 10)
        self.assertEqual(loaded["corner_radius"], 8)
        state_file.write_text("{broken", encoding="utf-8")
        with self.assertRaises(waybar.WaybarSettingsError):
            waybar.load_preferences(home=self.home, fonts=FONTS, nerd_font=NERD_FONT)


    def test_waybar_has_additional_neutral_design_themes_with_live_rendering(self):
        self.assertEqual(
            waybar.SURFACE_STYLES,
            ("capsule", "minimal", "flat", "translucent", "islands", "outline", "compact"),
        )
        forbidden = ("yellow", "orange", "brown", "#ffff00", "#ffa500", "#a52a2a")
        for style in waybar.SURFACE_STYLES:
            with self.subTest(style=style):
                preferences = self.preferences(surface_style=style)
                normalized = waybar.normalize_preferences(
                    preferences, fonts=FONTS, nerd_font=NERD_FONT
                )
                rendered = waybar.render_style(
                    normalized, "dark", root=ROOT, nerd_font=NERD_FONT
                ).decode("utf-8").lower()
                self.assertTrue(rendered)
                for token in forbidden:
                    self.assertNotIn(token, rendered)
        self.assertIn("transparent", waybar._surface_style_css("islands", "dark"))
        self.assertIn("border: 1px solid", waybar._surface_style_css("outline", "light"))
        self.assertIn("Compact", waybar._surface_style_css("compact", "dark"))

    def test_design_themes_do_not_change_the_existing_module_catalog_or_order(self):
        original_config = self.config_path.read_bytes()
        original = json.loads(original_config.decode("utf-8"))
        before = {
            "modules-left": list(original["modules-left"]),
            "modules-center": list(original["modules-center"]),
            "modules-right": list(original["modules-right"]),
        }
        for style in ("islands", "outline", "compact"):
            with patch.object(waybar.os, "geteuid", return_value=1000), patch.object(
                waybar, "request_reload", return_value=True
            ):
                waybar.apply_surface_style(
                    self.preferences(surface_style=style),
                    root=ROOT,
                    home=self.home,
                    fonts=FONTS,
                    nerd_font=NERD_FONT,
                )
            self.assertEqual(self.config_path.read_bytes(), original_config)
            rendered = json.loads(self.config_path.read_text(encoding="utf-8"))
            self.assertEqual({key: rendered[key] for key in before}, before)

    def test_first_run_infers_existing_custom_layout_before_any_style_is_changed(self):
        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        config["position"] = "bottom"
        config["height"] = 44
        config["spacing"] = 9
        config["modules-left"] = [
            "hyprland/window", "custom/launcher", "hyprland/workspaces"
        ]
        config["modules-center"] = ["mpris", "clock"]
        config["modules-right"] = [
            "custom/audio", "network", "custom/example"
        ]
        config["custom/example"] = {"format": "User custom module"}
        self.config_path.write_text(json.dumps(config), encoding="utf-8")
        preferences = waybar.load_preferences(
            home=self.home, fonts=FONTS, nerd_font=NERD_FONT
        )
        self.assertEqual(preferences["position"], "bottom")
        self.assertEqual(preferences["thickness"], 56)
        self.assertEqual(preferences["spacing"], 9)
        self.assertEqual(preferences["module_positions"]["window"], "left")
        self.assertEqual(preferences["module_positions"]["network"], "right")
        self.assertEqual(preferences["module_positions"]["cpu"], "hidden")
        self.assertEqual(preferences["module_sequence"][:5], [
            "window", "launcher", "workspaces", "media", "clock"
        ])
        self.assertEqual(preferences["module_order"], "custom")

    def test_surface_style_apply_preserves_existing_config_byte_for_byte(self):
        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        config["custom/example"] = {"format": "User custom module"}
        config["modules-left"].insert(0, "custom/example")
        original = (json.dumps(config, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        self.config_path.write_bytes(original)
        preferences = waybar.load_preferences(
            home=self.home, fonts=FONTS, nerd_font=NERD_FONT
        )
        preferences["surface_style"] = "islands"
        with patch.object(waybar.os, "geteuid", return_value=1000), patch.object(
            waybar, "request_reload", return_value=True
        ):
            result = waybar.apply_surface_style(
                preferences,
                root=ROOT,
                home=self.home,
                fonts=FONTS,
                nerd_font=NERD_FONT,
            )
        self.assertTrue(result["config_unchanged"])
        self.assertEqual(self.config_path.read_bytes(), original)
        self.assertIn("Islands", self.style_path.read_text(encoding="utf-8"))
        saved = self.config_home / "arch-hyprland-desktop" / "waybar.json"
        self.assertEqual(json.loads(saved.read_text(encoding="utf-8"))["surface_style"], "islands")

if __name__ == "__main__":
    unittest.main()
