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
        self.assertIn('local volumeController = (os.getenv("HOME") or "")', self.lua)
        self.assertIn('string.format("%q", volumeController) .. " up"', self.lua)
        self.assertIn('string.format("%q", volumeController) .. " down"', self.lua)
        self.assertIn('string.format("%q", volumeController) .. " mute"', self.lua)

    def test_ouroboros_dragon_talon_cursor_theme_is_configured_for_both_protocols(self):
        expected = (
            'hl.env("XCURSOR_THEME", "Ouroboros-Cursor")',
            'hl.env("HYPRCURSOR_THEME", "Ouroboros-Cursor")',
            'hl.env("XCURSOR_PATH", dataHome .. "/icons:" .. homePath .. "/.icons:/usr/share/icons")',
            'hl.env("XCURSOR_SIZE", "30")',
            'hl.env("HYPRCURSOR_SIZE", "30")',
        )
        for declaration in expected:
            with self.subTest(declaration=declaration):
                self.assertIn(declaration, self.lua)
                self.assertEqual(self.lua.count(declaration), 1)

    def test_desktop_uses_fractional_125_percent_scale_without_changing_physical_mode(self):
        self.assertIn('mode     = "highrr"', self.lua)
        self.assertIn("scale    = 1.25", self.lua)
        self.assertIn("force_zero_scaling = true", self.lua)

    def test_xwayland_clients_are_not_compositor_upscaled_on_fractional_desktop(self):
        self.assertIn("xwayland = {", self.lua)
        self.assertIn("force_zero_scaling = true", self.lua)
        self.assertIn('hl.env("SDL_VIDEO_WAYLAND_MODE_EMULATION", "1")', self.lua)
        self.assertIn('hl.env("SDL_VIDEO_WAYLAND_SCALE_TO_DISPLAY", "1")', self.lua)

    def test_gtk_prefers_wayland_with_x11_fallback_without_forcing_toolkit_scale(self):
        self.assertIn('hl.env("GDK_BACKEND", "wayland,x11")', self.lua)
        self.assertNotIn('hl.env("GDK_SCALE"', self.lua)
        self.assertNotIn('hl.env("GDK_DPI_SCALE"', self.lua)
        self.assertNotIn('hl.env("QT_SCALE_FACTOR"', self.lua)
        self.assertNotIn('hl.env("QT_QPA_PLATFORM"', self.lua)

    def test_sdl_games_inherit_wayland_mode_and_physical_scaling_hints(self):
        expected = (
            'hl.env("SDL_VIDEO_DRIVER", "wayland,x11")',
            'hl.env("SDL_VIDEO_WAYLAND_MODE_EMULATION", "1")',
            'hl.env("SDL_VIDEO_WAYLAND_SCALE_TO_DISPLAY", "1")',
        )
        for declaration in expected:
            with self.subTest(declaration=declaration):
                self.assertEqual(self.lua.count(declaration), 1)

    def test_requested_apps_start_with_expected_workspace_and_focus_policy(self):
        self.assertIn('initial_class = "(?i)^(firefox|navigator)$"', self.lua)
        self.assertIn('initial_class = "(?i)^spotify$"', self.lua)
        self.assertIn('initial_class = "(?i)^(discord|com[.]discordapp[.]Discord)$"', self.lua)
        self.assertIn('initial_class = "(?i)^(steam|steamwebhelper)$"', self.lua)
        self.assertEqual(self.lua.count('workspace = "1"'), 2)
        self.assertEqual(self.lua.count('workspace = "2 silent"'), 2)
        self.assertEqual(self.lua.count("no_initial_focus = true"), 2)

    def test_requested_application_autostart_commands_are_present(self):
        startup = (ROOT / "scripts/session/startup.py").read_text(encoding="utf-8")
        commands = (
            '("easyeffects", "--service-mode", "--hide-window"),',
            '("flatpak", "run", "com.discordapp.Discord"),',
            '("steam", "-silent"),',
            '("firefox",),',
            '("spotify-launcher",),',
        )
        for command in commands:
            with self.subTest(command=command):
                self.assertIn(command, startup)
        self.assertIn('hl.on("hyprland.start", function()', self.lua)
        self.assertIn('local home = os.getenv("HOME")', self.lua)
        self.assertIn(
            'hl.exec_cmd("/usr/bin/python3 " .. string.format("%q", startup))',
            self.lua,
        )
        self.assertIn('current/scripts/session/startup.py', self.lua)

    def test_requested_applications_remain_in_the_single_fixed_manifest(self):
        names = set(self.apps["workstation"]["packages"])
        self.assertTrue({"firefox", "easyeffects", "discord", "steam", "spotify"}.issubset(names))


if __name__ == "__main__":
    unittest.main()
