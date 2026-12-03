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

from settings import hyprland  # noqa: E402


class HyprlandStudioTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.home = Path(self.temporary.name) / "home"
        self.home.mkdir()
        self.config = self.home / ".config"
        self.environment = patch.dict(os.environ, {
            "HOME": str(self.home),
            "XDG_CONFIG_HOME": str(self.config),
        })
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def tearDown(self):
        self.temporary.cleanup()

    def test_defaults_match_the_project_hyprland_baseline(self):
        value = hyprland.normalize_preferences(hyprland.default_preferences())
        self.assertEqual(value["layout"], "dwindle")
        self.assertEqual(value["gaps_in"], 5)
        self.assertEqual(value["gaps_out"], 20)
        self.assertEqual(value["border_size"], 2)
        self.assertEqual(value["rounding"], 10)
        self.assertEqual(value["active_opacity"], 1.0)
        self.assertEqual(value["inactive_opacity"], 1.0)
        self.assertEqual(value["animation_preset"], "balanced")
        self.assertEqual(value["animation_speed"], 8)
        self.assertEqual(value["monitors"], [])
        self.assertEqual(value["input"], hyprland.default_input_preferences())

    def test_rejects_unknown_layout_ranges_and_arbitrary_fields(self):
        defaults = hyprland.default_preferences()
        invalid = (
            {**defaults, "layout": "exec"},
            {**defaults, "gaps_in": 21},
            {**defaults, "border_size": True},
            {**defaults, "rounding": -1},
            {**defaults, "active_opacity": 0.83},
            {**defaults, "inactive_opacity": 1.2},
            {**defaults, "command": "touch /tmp/not-allowed"},
            {**defaults, "animation_preset": "exec"},
            {**defaults, "animation_speed": 16},
            {**defaults, "animation_speed": True},
        )
        for value in invalid:
            with self.subTest(value=value):
                with self.assertRaises(hyprland.HyprlandSettingsError):
                    hyprland.normalize_preferences(value)

    def test_lua_renderer_emits_only_allowlisted_settings(self):
        preferences = {
            **hyprland.default_preferences(),
            "layout": "master",
            "gaps_in": 8,
            "gaps_out": 24,
            "border_size": 3,
            "rounding": 14,
            "active_opacity": 0.95,
            "inactive_opacity": 0.80,
            "animation_preset": "expressive",
            "animation_speed": 12,
        }
        rendered = hyprland.render_lua(preferences).decode("utf-8")
        self.assertIn('layout = "master"', rendered)
        self.assertIn("gaps_in = 8", rendered)
        self.assertIn("gaps_out = 24", rendered)
        self.assertIn("border_size = 3", rendered)
        self.assertIn("rounding = 14", rendered)
        self.assertIn("active_opacity = 0.95", rendered)
        self.assertIn("inactive_opacity = 0.80", rendered)
        self.assertNotIn("exec", rendered)
        self.assertNotIn("hl.monitor", rendered)
        self.assertIn('hl.curve("studioEase"', rendered)
        self.assertIn("speed = 12", rendered)
        self.assertIn('style = "popin 85%"', rendered)
        self.assertIn('style = "slidefade 12%"', rendered)

    def test_reduced_motion_disables_the_global_animation_tree(self):
        preferences = {
            **hyprland.default_preferences(),
            "animation_preset": "reduced_motion",
        }
        rendered = hyprland.render_lua(preferences).decode("utf-8")
        self.assertIn('leaf = "global", enabled = false', rendered)
        self.assertNotIn('hl.curve("studioEase"', rendered)
        self.assertNotIn('style = "popin', rendered)

    def test_schema_one_preferences_migrate_to_schema_two_animation_defaults(self):
        old = {
            "schema": 1,
            "layout": "master",
            "gaps_in": 7,
            "gaps_out": 21,
            "border_size": 3,
            "rounding": 12,
            "active_opacity": 0.95,
            "inactive_opacity": 0.90,
        }
        state_path = self.config / "arch-hyprland-desktop" / "hyprland-studio.json"
        state_path.parent.mkdir(parents=True)
        state_path.write_text(json.dumps(old), encoding="utf-8")
        migrated = hyprland.load_preferences(self.home)
        self.assertEqual(migrated["layout"], "master")
        self.assertEqual(migrated["gaps_in"], 7)
        self.assertEqual(migrated["rounding"], 12)
        self.assertEqual(migrated["animation_preset"], "balanced")
        self.assertEqual(migrated["animation_speed"], 8)
        self.assertEqual(migrated["monitors"], [])
        self.assertEqual(migrated["input"], hyprland.default_input_preferences())

    def test_apply_writes_private_module_state_and_dated_backups(self):
        module_dir = self.config / "hypr" / "arch-hyprland-desktop"
        module_dir.mkdir(parents=True)
        module = module_dir / "studio.lua"
        module.write_text("-- old module\n", encoding="utf-8")
        with patch.object(hyprland.os, "geteuid", return_value=1000):
            result = hyprland.apply_settings(
                {**hyprland.default_preferences(), "rounding": 16},
                home=self.home,
                reload=False,
            )
        self.assertIn("rounding = 16", module.read_text(encoding="utf-8"))
        state = self.config / "arch-hyprland-desktop" / "hyprland-studio.json"
        saved = json.loads(state.read_text(encoding="utf-8"))
        self.assertEqual(saved["schema"], 3)
        self.assertEqual(saved["rounding"], 16)
        self.assertEqual(stat.S_IMODE(state.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(module.stat().st_mode), 0o600)
        self.assertTrue(result["backups"])
        backup = list(module_dir.glob("studio.lua.backup.*"))
        self.assertEqual(len(backup), 1)
        self.assertEqual(backup[0].read_text(encoding="utf-8"), "-- old module\n")
        self.assertFalse(result["reloaded"])

    def test_hyprland_057_css_gap_output_is_verified_semantically(self):
        self.assertTrue(hyprland._css_gaps_match("5 5 5 5", 5))
        self.assertTrue(hyprland._css_gaps_match("5", 5))
        self.assertTrue(hyprland._css_gaps_match("5 5", 5))
        self.assertTrue(hyprland._css_gaps_match("5 5 5", 5))
        self.assertFalse(hyprland._css_gaps_match("5 6 5 6", 5))
        self.assertFalse(hyprland._css_gaps_match("5 5 5 5", 6))
        self.assertFalse(hyprland._css_gaps_match("invalid", 5))

    def test_window_opacity_is_reapplied_live_and_verified_after_reload(self):
        preferences = {
            **hyprland.default_preferences(),
            "active_opacity": 0.85,
            "inactive_opacity": 0.70,
        }
        runtime_lua = hyprland.render_runtime_opacity_lua(preferences)
        self.assertIn("active_opacity = 0.85", runtime_lua)
        self.assertIn("inactive_opacity = 0.70", runtime_lua)
        responses = ["ok", "ok"]
        expected = {
            "general.layout": ("str", preferences["layout"]),
            "general.gaps_in": ("css", preferences["gaps_in"]),
            "general.gaps_out": ("css", preferences["gaps_out"]),
            "general.border_size": ("int", preferences["border_size"]),
            "decoration.rounding": ("int", preferences["rounding"]),
            "decoration.active_opacity": ("float", preferences["active_opacity"]),
            "decoration.inactive_opacity": ("float", preferences["inactive_opacity"]),
        }
        expected.update({
            "input.sensitivity": ("float", preferences["input"]["sensitivity"]),
            "input.accel_profile": ("str", preferences["input"]["accel_profile"]),
            "input.left_handed": ("bool", False),
            "input.touchpad.natural_scroll": ("bool", False),
            "input.touchpad.tap_to_click": ("bool", True),
            "input.touchpad.disable_while_typing": ("bool", True),
        })
        responses.extend(
            json.dumps({"css": " ".join([str(value)] * 4)})
            if kind == "css" else json.dumps({kind: value})
            for kind, value in expected.values()
        )
        with patch.object(hyprland, "_hyprctl", side_effect=responses) as command:
            hyprland.reload_and_verify(preferences)
        self.assertEqual(command.call_args_list[0].args[0], ["reload"])
        self.assertEqual(command.call_args_list[1].args[0], ["eval", runtime_lua])
        self.assertEqual(
            [call.args[0][2] for call in command.call_args_list[2:]],
            list(expected),
        )

    def test_failed_live_verification_restores_module_and_preferences(self):
        module_dir = self.config / "hypr" / "arch-hyprland-desktop"
        module_dir.mkdir(parents=True)
        module = module_dir / "studio.lua"
        module.write_text("-- last known good\n", encoding="utf-8")
        state_dir = self.config / "arch-hyprland-desktop"
        state_dir.mkdir(parents=True)
        state = state_dir / "hyprland-studio.json"
        old_state = {"schema": 1, **hyprland.default_preferences()}
        state.write_text(json.dumps(old_state), encoding="utf-8")
        with (
            patch.object(hyprland.os, "geteuid", return_value=1000),
            patch.object(hyprland, "reload_and_verify", side_effect=hyprland.HyprlandSettingsError("simulated rejection")),
            patch.object(hyprland, "_hyprctl", return_value="ok"),
        ):
            with self.assertRaises(hyprland.HyprlandSettingsError) as raised:
                hyprland.apply_settings(
                    {**hyprland.default_preferences(), "gaps_in": 9},
                    home=self.home,
                )
        self.assertIn("simulated rejection", str(raised.exception))
        self.assertEqual(module.read_text(encoding="utf-8"), "-- last known good\n")
        self.assertEqual(json.loads(state.read_text(encoding="utf-8")), old_state)

    def test_protected_storage_and_symlink_paths_are_rejected(self):
        with patch.dict(os.environ, {"XDG_CONFIG_HOME": "/mnt/storage/forbidden"}):
            with self.assertRaises(hyprland.HyprlandSettingsError):
                hyprland.load_preferences(home=self.home)
        outside = self.home / "outside"
        outside.mkdir()
        self.config.mkdir()
        linked = self.config / "hypr"
        linked.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(hyprland.HyprlandSettingsError):
            hyprland.load_preferences(home=self.home)


    def test_schema_two_preferences_migrate_to_schema_three(self):
        old = {"schema": 2, **{
            key: value for key, value in hyprland.default_preferences().items()
            if key not in {"monitors", "input"}
        }}
        old["layout"] = "master"
        state_path = self.config / "arch-hyprland-desktop" / "hyprland-studio.json"
        state_path.parent.mkdir(parents=True)
        state_path.write_text(json.dumps(old), encoding="utf-8")
        migrated = hyprland.load_preferences(self.home)
        self.assertEqual(migrated["layout"], "master")
        self.assertEqual(migrated["monitors"], [])
        self.assertEqual(migrated["input"]["accel_profile"], "adaptive")

    def test_monitor_scale_choices_only_include_whole_logical_pixel_dimensions(self):
        valid = hyprland.available_monitor_scales("1920x1080@60")
        self.assertIn(1.0, valid)
        self.assertIn(1.25, valid)
        self.assertIn(1.5, valid)
        self.assertNotIn(1.4, valid)
        self.assertEqual(valid, sorted(set(valid)))

    def test_monitor_mode_and_profiles_are_strictly_bounded(self):
        self.assertEqual(hyprland.normalize_monitor_mode("2560x1440@155.00Hz"), "2560x1440@155")
        valid = [{"output": "DP-2", "mode": "2560x1440@155", "position": "auto", "scale": 1.0}]
        self.assertEqual(hyprland.normalize_monitor_profiles(valid), valid)
        invalid = (
            [{**valid[0], "output": 'DP-2"; os.execute("bad'}],
            [{**valid[0], "mode": "preferred; exec bad"}],
            [{**valid[0], "position": "0x0; exec bad"}],
            [{**valid[0], "scale": 3.1}],
            [{**valid[0], "mode": "1920x1080@60", "scale": 1.4}],
            [valid[0], valid[0]],
        )
        for profile in invalid:
            with self.subTest(profile=profile):
                with self.assertRaises(hyprland.HyprlandSettingsError):
                    hyprland.normalize_monitor_profiles(profile)

    def test_input_preferences_reject_unknown_values_and_unbounded_sensitivity(self):
        defaults = hyprland.default_input_preferences()
        for value in (
            {**defaults, "sensitivity": 1.05},
            {**defaults, "sensitivity": 0.13},
            {**defaults, "accel_profile": "custom shell"},
            {**defaults, "tap_to_click": "yes"},
            {**defaults, "exec": "touch /tmp/no"},
        ):
            with self.subTest(value=value):
                with self.assertRaises(hyprland.HyprlandSettingsError):
                    hyprland.normalize_input_preferences(value)

    def test_monitor_inventory_filters_untrusted_entries_and_modes(self):
        raw = [
            {
                "name": "DP-2", "width": 2560, "height": 1440,
                "refreshRate": 154.99, "scale": 1.0, "x": 0, "y": 0,
                "availableModes": ["2560x1440@155.00Hz", "1920x1080@60.00Hz", "bad;exec"],
            },
            {
                "name": 'DP-3";exec', "width": 1, "height": 1,
                "refreshRate": 60.0, "scale": 1.0, "availableModes": [],
            },
            {
                "name": "DP-4", "width": float("nan"), "height": 1080,
                "refreshRate": 60.0, "scale": 1.0, "availableModes": [],
            },
        ]
        parsed = hyprland.parse_monitor_inventory(json.dumps(raw))
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["output"], "DP-2")
        self.assertIn("2560x1440@155", parsed[0]["available_modes"])
        self.assertIn("1920x1080@60", parsed[0]["available_modes"])
        self.assertNotIn("bad;exec", parsed[0]["available_modes"])


    def test_monitor_inventory_query_includes_inactive_outputs(self):
        monitor = {
            "name": "DP-3", "width": 1920, "height": 1080,
            "refreshRate": 60.0, "scale": 1.0, "x": 0, "y": 0,
            "availableModes": ["1920x1080@60.000Hz"],
        }
        with patch.object(hyprland, "_hyprctl", return_value=json.dumps([monitor])) as command:
            inventory = hyprland.get_connected_monitors()
        self.assertEqual(command.call_args.args[0], ["-j", "monitors", "all"])
        self.assertEqual(inventory[0]["output"], "DP-3")
        self.assertIn("1920x1080@60", inventory[0]["available_modes"])


    def test_disabled_connected_output_uses_advertised_mode_for_configuration(self):
        raw = [{
            "name": "HDMI-A-1", "disabled": True,
            "width": 0, "height": 0, "refreshRate": 0.0, "scale": 0.0,
            "availableModes": ["1920x1080@60.000Hz", "1280x720@60.000Hz"],
        }]
        parsed = hyprland.parse_monitor_inventory(json.dumps(raw))
        self.assertEqual(len(parsed), 1)
        self.assertFalse(parsed[0]["enabled"])
        self.assertEqual(parsed[0]["current_mode"], "1920x1080@60")
        self.assertEqual(parsed[0]["width"], 1920)
        self.assertEqual(parsed[0]["height"], 1080)
        self.assertEqual(parsed[0]["scale"], 1.0)
        self.assertEqual(parsed[0]["available_modes"], ["1920x1080@60", "1280x720@60"])

    def test_active_output_with_non_finite_geometry_is_ignored(self):
        raw = [{
            "name": "DP-3", "disabled": False,
            "width": float("nan"), "height": 1080,
            "refreshRate": 60.0, "scale": 1.0,
            "availableModes": ["1920x1080@60Hz"],
        }]
        self.assertEqual(hyprland.parse_monitor_inventory(raw), [])

    def test_monitor_mode_normalization_preserves_three_decimal_refresh_rate(self):
        self.assertEqual(hyprland.normalize_monitor_mode("1920x1080@59.951Hz"), "1920x1080@59.951")
        self.assertEqual(hyprland.normalize_monitor_mode("1920x1080@59.940"), "1920x1080@59.94")

    def test_lua_renderer_emits_validated_monitor_and_input_profiles(self):
        preferences = hyprland.default_preferences()
        preferences["monitors"] = [{
            "output": "DP-2", "mode": "2560x1440@155",
            "position": "auto-right", "scale": 1.25,
        }]
        preferences["input"] = {
            **hyprland.default_input_preferences(),
            "sensitivity": -0.25,
            "accel_profile": "flat",
            "left_handed": True,
            "touchpad_natural_scroll": True,
            "tap_to_click": False,
        }
        rendered = hyprland.render_lua(preferences).decode("utf-8")
        self.assertIn("hl.monitor({", rendered)
        self.assertIn('output = "DP-2"', rendered)
        self.assertIn('mode = "2560x1440@155"', rendered)
        self.assertIn('position = "auto-right"', rendered)
        self.assertIn("scale = 1.25", rendered)
        self.assertIn('accel_profile = "flat"', rendered)
        self.assertIn("sensitivity = -0.25", rendered)
        self.assertIn("left_handed = true", rendered)
        self.assertIn("natural_scroll = true", rendered)
        self.assertIn("tap_to_click = false", rendered)

    def test_monitor_verification_waits_for_drm_mode_switch_to_settle(self):
        profile = [{
            "output": "DP-1",
            "mode": "2560x1440@155",
            "position": "auto",
            "scale": 1.0,
        }]
        old_inventory = [{
            "output": "DP-1", "enabled": True, "width": 2560, "height": 1440,
            "refresh_rate": 59.951, "scale": 1.0,
        }]
        applied_inventory = [{
            "output": "DP-1", "enabled": True, "width": 2560, "height": 1440,
            "refresh_rate": 154.99, "scale": 1.0,
        }]
        with (
            patch.object(
                hyprland, "get_connected_monitors",
                side_effect=[old_inventory, applied_inventory],
            ) as inventory,
            patch.object(hyprland.time, "sleep") as sleep,
        ):
            hyprland.wait_for_monitor_profiles(
                profile, timeout_seconds=1.0, poll_interval=0.01
            )
        self.assertEqual(inventory.call_count, 2)
        sleep.assert_called_once()

    def test_monitor_verification_times_out_with_last_observed_mode(self):
        profile = [{
            "output": "DP-1",
            "mode": "2560x1440@155",
            "position": "auto",
            "scale": 1.0,
        }]
        old_inventory = [{
            "output": "DP-1", "enabled": True, "width": 2560, "height": 1440,
            "refresh_rate": 59.951, "scale": 1.0,
        }]
        with patch.object(hyprland, "get_connected_monitors", return_value=old_inventory):
            with self.assertRaisesRegex(
                hyprland.HyprlandSettingsError,
                "59.951 Hz, expected 155.000 Hz",
            ):
                hyprland.wait_for_monitor_profiles(profile, timeout_seconds=0.0)

    def test_base_monitor_profile_uses_safe_fallback_and_runtime_selection(self):
        config = (ROOT / "config" / "hyprland" / "hyprland.lua").read_text(encoding="utf-8")
        self.assertIn('output   = ""', config)
        self.assertIn('mode     = "preferred"', config)
        self.assertIn("monitor_auto.py", config)
        self.assertNotIn("desc:AOC Q27G2SG4", config)
        self.assertNotIn("2560x1440@155", config)

    def test_saved_monitor_verification_checks_active_mode_and_scale(self):
        prefs = hyprland.default_preferences()
        prefs["monitors"] = [{
            "output": "DP-2", "mode": "2560x1440@155",
            "position": "auto", "scale": 1.25,
        }]
        expected = {
            "general.layout": {"str": "dwindle"},
            "general.gaps_in": {"css": "5 5 5 5"},
            "general.gaps_out": {"css": "20 20 20 20"},
            "general.border_size": {"int": 2},
            "decoration.rounding": {"int": 10},
            "decoration.active_opacity": {"float": 1.0},
            "decoration.inactive_opacity": {"float": 1.0},
            "input.sensitivity": {"float": 0.0},
            "input.accel_profile": {"str": "adaptive"},
            "input.left_handed": {"bool": false},
            "input.touchpad.natural_scroll": {"bool": false},
            "input.touchpad.tap_to_click": {"bool": true},
            "input.touchpad.disable_while_typing": {"bool": true},
        }
        responses = ["ok", "ok", *(json.dumps(value) for value in expected.values())]
        inventory = [{
            "name": "DP-2", "disabled": False, "width": 2560, "height": 1440,
            "refreshRate": 155.0, "scale": 1.25, "x": 0, "y": 0,
            "availableModes": ["2560x1440@155.00Hz"],
        }]
        responses.append(json.dumps(inventory))
        with patch.object(hyprland, "_hyprctl", side_effect=responses):
            hyprland.reload_and_verify(prefs)
        parsed_inventory = hyprland.parse_monitor_inventory(json.dumps(inventory))
        mismatched_inventory = [{
            **parsed_inventory[0], "width": 1920, "height": 1080,
            "refresh_rate": 60.0, "scale": 1.0,
        }]
        with patch.object(hyprland, "get_connected_monitors", return_value=mismatched_inventory):
            with self.assertRaisesRegex(hyprland.HyprlandSettingsError, "1920x1080"):
                hyprland.wait_for_monitor_profiles(prefs["monitors"], timeout_seconds=0.0)
        disabled_inventory = [{**parsed_inventory[0], "enabled": False}]
        with patch.object(hyprland, "get_connected_monitors", return_value=disabled_inventory):
            with self.assertRaisesRegex(hyprland.HyprlandSettingsError, "still disabled"):
                hyprland.wait_for_monitor_profiles(prefs["monitors"], timeout_seconds=0.0)
        with patch.object(hyprland, "get_connected_monitors", return_value=[]):
            with self.assertRaisesRegex(hyprland.HyprlandSettingsError, "not currently reported"):
                hyprland.wait_for_monitor_profiles(prefs["monitors"], timeout_seconds=0.0)


if __name__ == "__main__":
    unittest.main()
