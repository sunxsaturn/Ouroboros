from pathlib import Path
import tomllib
import unittest


ROOT = Path(__file__).resolve().parents[1]


class WorkstationProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lua = (ROOT / "config/hyprland/hyprland.lua").read_text(encoding="utf-8")
        cls.base = [
            line.split("#", 1)[0].strip()
            for line in (ROOT / "manifests/base.txt").read_text(encoding="utf-8").splitlines()
            if line.split("#", 1)[0].strip()
        ]
        cls.apps = tomllib.loads(
            (ROOT / "manifests/applications.toml").read_text(encoding="utf-8")
        )

    def test_requested_super_shortcuts_are_in_the_managed_hyprland_profile(self):
        expected = (
            'hl.bind(mainMod .. " + Return", hl.dsp.exec_cmd(terminal))',
            'hl.bind(mainMod .. " + D", hl.dsp.exec_cmd(menu))',
            'hl.bind(mainMod .. " + R", hl.dsp.exec_cmd(browser))',
            'hl.bind(mainMod .. " + Q", hl.dsp.window.close())',
        )
        for declaration in expected:
            with self.subTest(declaration=declaration):
                self.assertIn(declaration, self.lua)

    def test_fn_row_media_controls_use_standard_xf86_keysyms(self):
        expected = (
            'hl.bind("XF86AudioRaiseVolume"',
            'hl.bind("XF86AudioLowerVolume"',
            'hl.bind("XF86AudioMute"',
            'hl.bind("XF86AudioPlay"',
            'hl.bind("XF86AudioPrev"',
            'hl.bind("XF86AudioNext"',
        )
        for declaration in expected:
            with self.subTest(declaration=declaration):
                self.assertIn(declaration, self.lua)
        self.assertIn("playerctl", self.base)
        self.assertIn("wpctl set-volume -l 1.0", self.lua)

    def test_requested_apps_start_with_expected_workspace_and_focus_policy(self):
        self.assertIn('initial_class = "(?i)^(firefox|navigator)$"', self.lua)
        self.assertIn('initial_class = "(?i)^spotify$"', self.lua)
        self.assertIn('initial_class = "(?i)^(discord|com[.]discordapp[.]Discord)$"', self.lua)
        self.assertIn('initial_class = "(?i)^(steam|steamwebhelper)$"', self.lua)
        self.assertEqual(self.lua.count('workspace = "1"'), 2)
        self.assertEqual(self.lua.count('workspace = "2 silent"'), 2)
        self.assertEqual(self.lua.count("no_initial_focus = true"), 2)

    def test_requested_application_autostart_commands_are_present(self):
        commands = (
            'hl.exec_cmd("easyeffects --service-mode --hide-window")',
            'hl.exec_cmd("flatpak run com.discordapp.Discord")',
            'hl.exec_cmd("steam -silent")',
            'hl.exec_cmd("firefox")',
            'hl.exec_cmd("spotify-launcher")',
        )
        for command in commands:
            with self.subTest(command=command):
                self.assertIn(command, self.lua)

    def test_requested_applications_remain_in_the_single_fixed_manifest(self):
        names = set(self.apps["workstation"]["packages"])
        self.assertTrue({"firefox", "easyeffects", "discord", "steam", "spotify"}.issubset(names))


if __name__ == "__main__":
    unittest.main()
