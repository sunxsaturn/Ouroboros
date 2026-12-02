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
        self.assertNotIn("monitor", rendered)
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
        self.assertEqual(saved["schema"], 2)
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
            with self.assertRaises(hyprland.HyprlandSettingsError):
                hyprland.apply_settings(
                    {**hyprland.default_preferences(), "gaps_in": 9},
                    home=self.home,
                )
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


if __name__ == "__main__":
    unittest.main()
