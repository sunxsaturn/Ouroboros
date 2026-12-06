import ast
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts.settings import keybindings


ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "config/hyprland/hyprland.lua").read_text(encoding="utf-8")


class KeybindingSettingsTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.home = Path(self.temporary.name)
        self.config = self.home / ".config/hypr/hyprland.lua"
        self.config.parent.mkdir(parents=True)
        self.config.write_text(SOURCE, encoding="utf-8")
        self.environment = patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.home / ".config")})
        self.environment.start()

    def tearDown(self):
        self.environment.stop()
        self.temporary.cleanup()

    def test_keybinding_module_has_one_definition_per_controller_function(self):
        path = ROOT / "scripts/settings/keybindings.py"
        module = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        names = (
            "_command_labels", "_items", "_render_source", "load_keybindings",
            "_atomic_write", "_reload_hyprland", "apply_binding", "filter_keybindings",
        )
        definitions = [node.name for node in module.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
        for name in names:
            with self.subTest(name=name):
                self.assertEqual(definitions.count(name), 1)
    def test_loads_all_45_default_shortcuts_from_tracked_profile(self):
        items = keybindings.load_keybindings(ROOT)
        self.assertEqual(len(items), 45)
        shortcuts = {item.binding_id: item.shortcut for item in items}
        self.assertEqual(shortcuts["terminal"], "SUPER + Return")
        self.assertEqual(shortcuts["launcher"], "SUPER + D")
        self.assertEqual(shortcuts["firefox"], "SUPER + R")
        self.assertEqual(shortcuts["close-window"], "SUPER + Q")
        self.assertEqual(shortcuts["power-menu"], "SUPER + SHIFT + X")
        self.assertEqual(shortcuts["volume-up"], "XF86AudioRaiseVolume")
        self.assertEqual(shortcuts["volume-down"], "XF86AudioLowerVolume")
        self.assertEqual(shortcuts["mute"], "XF86AudioMute")
        self.assertEqual(shortcuts["mic-volume-up"], "SUPER + SHIFT + XF86AudioRaiseVolume")
        self.assertEqual(shortcuts["mic-volume-down"], "SUPER + SHIFT + XF86AudioLowerVolume")
        self.assertEqual(shortcuts["mic-mute"], "SUPER + SHIFT + XF86AudioMute")
        self.assertEqual(shortcuts["play-pause"], "XF86AudioPlay")
        self.assertEqual(shortcuts["previous-track"], "XF86AudioPrev")
        self.assertEqual(shortcuts["next-track"], "XF86AudioNext")
        self.assertEqual(next(x for x in items if x.binding_id == "screenshot-monitor").shortcut, "Print")
        self.assertEqual(next(x for x in items if x.binding_id == "workspace-10").shortcut, "SUPER + 0")
        self.assertEqual(next(x for x in items if x.binding_id == "move-window").shortcut, "SUPER + mouse:272")

    def test_media_keysyms_are_accepted_without_modifiers(self):
        self.assertEqual(keybindings._validate_shortcut("XF86AudioPlay", "play-pause"), "XF86AudioPlay")
        self.assertEqual(keybindings._validate_shortcut("XF86AudioRaiseVolume", "volume-up"), "XF86AudioRaiseVolume")

    def test_home_lookup_falls_back_to_tracked_defaults_without_writing(self):
        self.config.unlink()
        items = keybindings.load_keybindings(ROOT, home=self.home)
        self.assertEqual(len(items), 45)
        self.assertFalse(self.config.exists())

    def test_reflects_modified_main_modifier_and_application_commands(self):
        source = SOURCE.replace('local mainMod = "SUPER"', 'local mainMod = "ALT"')
        source = source.replace('local terminal = "kitty"', 'local terminal = "foot"')
        self.config.write_text(source, encoding="utf-8")
        items = keybindings.load_keybindings(home=self.home)
        self.assertEqual(items[0].shortcut, "ALT + Return")
        self.assertEqual(items[0].action, "Open terminal (foot)")

    def test_filters_shortcut_action_and_category(self):
        items = keybindings.load_keybindings(ROOT)
        self.assertEqual(len(keybindings.filter_keybindings(items, "shift + 0")), 1)
        self.assertIn("Switch to workspace 10", [x.action for x in keybindings.filter_keybindings(items, "workspace 10")])
        self.assertEqual(len(keybindings.filter_keybindings(items, "APPLICATIONS")), 4)

    def test_rejects_changed_legacy_declarations_before_allowing_edits(self):
        damaged = SOURCE.replace(
            'hl.bind(mainMod .. " + Return", hl.dsp.exec_cmd(terminal))',
            'hl.bind(mainMod .. " + T", hl.dsp.exec_cmd(terminal))',
        )
        self.config.write_text(damaged, encoding="utf-8")
        with self.assertRaises(keybindings.KeybindingError):
            keybindings.load_keybindings(home=self.home)
        unsupported = SOURCE.replace('local mainMod = "SUPER"', 'local mainMod = "ALTGR"')
        self.config.write_text(unsupported, encoding="utf-8")
        with self.assertRaises(keybindings.KeybindingError):
            keybindings.load_keybindings(home=self.home)

    def test_refuses_to_overwrite_custom_executable_code_in_legacy_section(self):
        custom = SOURCE.replace(
            'hl.bind(mainMod .. " + D", hl.dsp.exec_cmd(menu))',
            'hl.bind(mainMod .. " + D", hl.dsp.exec_cmd(menu))\n'
            'hl.bind(mainMod .. " + P", hl.dsp.exec_cmd("personal-script"))',
        )
        self.config.write_text(custom, encoding="utf-8")
        with self.assertRaisesRegex(keybindings.KeybindingError, "Custom executable code"):
            keybindings.apply_binding(
                "terminal", "SUPER + CTRL + T", home=self.home,
                runner=lambda argv, **kwargs: subprocess.CompletedProcess(argv, 0, "", ""),
            )
        self.assertIn('hl.bind(mainMod .. " + P", hl.dsp.exec_cmd("personal-script"))',
                      self.config.read_text(encoding="utf-8"))

    def test_migration_preserves_existing_comments_outside_managed_block(self):
        with patch.object(keybindings.shutil, "which", return_value="/usr/bin/hyprctl"):
            keybindings.apply_binding(
                "terminal", "SUPER + CTRL + T", home=self.home,
                runner=lambda argv, **kwargs: subprocess.CompletedProcess(argv, 0, "", ""),
            )
        updated = self.config.read_text(encoding="utf-8")
        self.assertIn("-- Hyprshot screenshots:", updated)
        self.assertIn(keybindings.START_MARKER, updated)
        self.assertIn(keybindings.END_MARKER, updated)

    def test_rejects_invalid_and_duplicate_shortcuts(self):
        items = keybindings.load_keybindings(ROOT)
        with self.assertRaises(keybindings.KeybindingError):
            keybindings._validate_shortcut("SUPER ; touch /tmp/x", "terminal")
        with self.assertRaises(keybindings.KeybindingError):
            keybindings.apply_binding(
                "terminal", "SUPER + E", home=self.home,
                runner=lambda argv, **kwargs: subprocess.CompletedProcess(argv, 0, "", ""),
            )

    def test_apply_saves_backup_and_reloads_hyprland(self):
        calls = []
        def runner(argv, **kwargs):
            calls.append(argv)
            return subprocess.CompletedProcess(argv, 0, "ok", "")
        with patch.object(keybindings.shutil, "which", return_value="/usr/bin/hyprctl"):
            message = keybindings.apply_binding(
                "terminal", "SUPER + CTRL + T", home=self.home, runner=runner
            )
        self.assertIn("Saved and reloaded", message)
        self.assertIn("SUPER + CTRL + T", self.config.read_text(encoding="utf-8"))
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][-1], "reload")
        self.assertTrue(list(self.config.parent.glob("hyprland.lua.backup.*")))

    def test_duplicate_binding_is_rejected_without_writing(self):
        before = self.config.read_bytes()
        with patch.object(keybindings.shutil, "which", return_value="/usr/bin/hyprctl"):
            with self.assertRaises(keybindings.KeybindingError):
                keybindings.apply_binding("terminal", "SUPER + E", home=self.home)
        self.assertEqual(self.config.read_bytes(), before)

    def test_failed_reload_rolls_back_file_and_retries_reload(self):
        before = self.config.read_bytes()
        attempts = []
        def runner(argv, **kwargs):
            attempts.append(argv)
            code = 1 if len(attempts) == 1 else 0
            return subprocess.CompletedProcess(argv, code, "", "synthetic reload failure" if code else "")
        with patch.object(keybindings.shutil, "which", return_value="/usr/bin/hyprctl"):
            with self.assertRaisesRegex(keybindings.KeybindingError, "rolled back"):
                keybindings.apply_binding("terminal", "SUPER + T", home=self.home, runner=runner)
        self.assertEqual(self.config.read_bytes(), before)
        self.assertEqual(len(attempts), 2)

    def test_managed_block_metadata_must_match_actual_bind_declarations(self):
        with patch.object(keybindings.shutil, "which", return_value="/usr/bin/hyprctl"):
            keybindings.apply_binding("terminal", "SUPER + T", home=self.home, runner=lambda argv, **kw: subprocess.CompletedProcess(argv, 0, "", ""))
        raw = self.config.read_text(encoding="utf-8").replace(
            'hl.bind("SUPER + T", hl.dsp.exec_cmd(terminal))',
            'hl.bind("SUPER + Q", hl.dsp.exec_cmd(terminal))',
        )
        self.config.write_text(raw, encoding="utf-8")
        with self.assertRaises(keybindings.KeybindingError):
            keybindings.load_keybindings(home=self.home)

    def test_rejects_symlinked_active_configuration(self):
        target = self.home / "real.lua"
        target.write_text(SOURCE, encoding="utf-8")
        self.config.unlink()
        self.config.symlink_to(target)
        with self.assertRaises(keybindings.KeybindingError):
            keybindings.load_keybindings(home=self.home)


if __name__ == "__main__":
    unittest.main()
