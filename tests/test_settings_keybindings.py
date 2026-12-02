from pathlib import Path
import tempfile
import unittest

from scripts.settings import keybindings


ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "config/hyprland/hyprland.lua").read_text(encoding="utf-8")


class KeybindingReferenceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        config = self.root / "config/hyprland"
        config.mkdir(parents=True)
        self.path = config / "hyprland.lua"
        self.path.write_text(SOURCE, encoding="utf-8")

    def tearDown(self):
        self.temporary.cleanup()

    def test_parses_the_complete_read_only_shortcut_reference(self):
        items = keybindings.load_keybindings(self.root)
        self.assertEqual(len(items), 34)
        self.assertEqual(
            next(item for item in items if item.shortcut == "Print").action,
            "Capture active monitor",
        )
        self.assertEqual(
            next(item for item in items if item.shortcut == "SUPER + Print").action,
            "Capture active window",
        )
        self.assertEqual(
            next(item for item in items if item.shortcut == "SUPER + SHIFT + Print").action,
            "Select screenshot region",
        )
        self.assertEqual(
            next(item for item in items if item.shortcut == "SUPER + 0").action,
            "Switch to workspace 10",
        )
        self.assertEqual(
            next(item for item in items if item.shortcut == "SUPER + SHIFT + 0").action,
            "Move active window to workspace 10",
        )
        self.assertEqual(
            next(item for item in items if item.shortcut == "SUPER + Left Mouse Button").action,
            "Move window within the workspace",
        )
        self.assertEqual(
            next(item for item in items if item.shortcut == "SUPER + Right Mouse Button").action,
            "Resize active window",
        )

    def test_reflects_the_configured_modifier_and_application_names(self):
        source = SOURCE.replace('local mainMod = "SUPER"', 'local mainMod = "ALT"')
        source = source.replace('local terminal = "kitty"', 'local terminal = "foot"')
        self.path.write_text(source, encoding="utf-8")
        items = keybindings.load_keybindings(self.root)
        self.assertEqual(items[0].shortcut, "ALT + Q")
        self.assertEqual(items[0].action, "Open terminal (foot)")

    def test_search_matches_shortcut_action_and_category_case_insensitively(self):
        items = keybindings.load_keybindings(self.root)
        self.assertEqual(len(keybindings.filter_keybindings(items, "shift + 0")), 1)
        self.assertIn(
            "Switch to workspace 10",
            [item.action for item in keybindings.filter_keybindings(items, "workspace 10")],
        )
        self.assertEqual(len(keybindings.filter_keybindings(items, "APPLICATIONS")), 3)

    def test_rejects_changed_binding_unsupported_modifier_and_changed_workspace_loop(self):
        self.path.write_text(SOURCE.replace('" + Q"', '" + T"'), encoding="utf-8")
        with self.assertRaises(keybindings.KeybindingError):
            keybindings.load_keybindings(self.root)
        changed_modifier = SOURCE.replace('local mainMod = "SUPER"', 'local mainMod = "ALTGR"')
        self.path.write_text(changed_modifier, encoding="utf-8")
        with self.assertRaises(keybindings.KeybindingError):
            keybindings.load_keybindings(self.root)
        changed_loop = SOURCE.replace("for i = 1, 10 do", "for i = 1, 9 do")
        self.path.write_text(changed_loop, encoding="utf-8")
        with self.assertRaises(keybindings.KeybindingError):
            keybindings.load_keybindings(self.root)

    def test_rejects_modified_screenshot_binding(self):
        source = SOURCE.replace('hl.bind("Print", hl.dsp.exec_cmd("hyprshot -m output -m active"))',
                                'hl.bind("Print", hl.dsp.exec_cmd("grim"))')
        self.path.write_text(source, encoding="utf-8")
        with self.assertRaises(keybindings.KeybindingError):
            keybindings.load_keybindings(self.root)

    def test_rejects_noncanonical_uppercase_print_keysym(self):
        source = SOURCE.replace('hl.bind("Print", hl.dsp.exec_cmd("hyprshot -m output -m active"))',
                                'hl.bind("PRINT", hl.dsp.exec_cmd("hyprshot -m output -m active"))')
        self.path.write_text(source, encoding="utf-8")
        with self.assertRaises(keybindings.KeybindingError):
            keybindings.load_keybindings(self.root)

    def test_rejects_missing_or_modified_mouse_window_bindings(self):
        source = SOURCE.replace(
            'hl.bind(mainMod .. " + mouse:272", hl.dsp.window.drag(), { mouse = true })',
            'hl.bind(mainMod .. " + mouse:272", hl.dsp.exec_cmd("kitty"), { mouse = true })',
        )
        self.path.write_text(source, encoding="utf-8")
        with self.assertRaises(keybindings.KeybindingError):
            keybindings.load_keybindings(self.root)

        source = SOURCE.replace(
            'hl.bind(mainMod .. " + mouse:273", hl.dsp.window.resize(), { mouse = true })',
            '',
        )
        self.path.write_text(source, encoding="utf-8")
        with self.assertRaises(keybindings.KeybindingError):
            keybindings.load_keybindings(self.root)

    def test_rejects_symlinked_configuration(self):
        real = self.root / "real.lua"
        real.write_text(SOURCE, encoding="utf-8")
        self.path.unlink()
        self.path.symlink_to(real)
        with self.assertRaises(keybindings.KeybindingError):
            keybindings.load_keybindings(self.root)


if __name__ == "__main__":
    unittest.main()
