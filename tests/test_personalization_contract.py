from __future__ import annotations
import configparser, json, re, tomllib, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
def read(path): return (ROOT / path).read_text(encoding='utf-8')

class DesktopPersonalizationContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.desktop = tomllib.loads(read('config/desktop.toml'))
        cls.hypr = read('config/hyprland/hyprland.lua')
        cls.waybar = json.loads(read('config/waybar/config.jsonc'))
        cls.dark = read('config/waybar/themes/dark.css')
        cls.wallpaper = read('scripts/wallpaper/engine.py')
        cls.accent_policy = read('scripts/accent_policy.py')
        cls.zsh = read('config/zsh/.zshrc')
        cls.startup = read('scripts/session/startup.py')
        cls.m5 = read('docs/m5-visual-customization.md').lower()
        cls.m6 = read('docs/m6-wallpaper-system.md')

    def test_keyboard_and_idle_behavior(self):
        self.assertEqual(self.desktop['keyboard'], {'layout':'us','variant':'intl','dead_keys':True})
        self.assertFalse(self.desktop['session']['automatic_screen_off'])
        self.assertFalse(self.desktop['session']['inactivity_lock'])
        self.assertIn('kb_layout  = "us"', self.hypr)
        self.assertIn('kb_variant = "intl"', self.hypr)

    def test_monitor_selection_and_saved_profile_precedence(self):
        self.assertEqual(self.desktop['display']['mode_policy'], 'highest-resolution-then-highest-refresh-at-that-resolution')
        monitor = read('scripts/settings/monitor_auto.py').lower()
        for token in ('highest','refresh','saved','verify','no runtime mode mutation'): self.assertIn(token, monitor)
        self.assertNotIn('"keyword", "monitor"', monitor)

    def test_hyprland_keybindings_and_window_personalizations(self):
        for token in ('hl.bind(mainMod .. " + Return"','hl.bind(mainMod .. " + E"','hl.bind(mainMod .. " + D"','hl.bind(mainMod .. " + R"','hl.bind("Print"','XF86AudioRaiseVolume','XF86AudioMute','hl.bind(mainMod .. " + SHIFT + X"','active_opacity = 0.95','inactive_opacity = 0.90','rounding = 10','gaps_in = 5','gaps_out = 20','no_initial_focus = true'): self.assertIn(token, self.hypr)

    def test_waybar_layout_and_glass_surfaces(self):
        self.assertEqual(self.waybar['position'], 'top')
        self.assertEqual(self.waybar['height'], 64)
        self.assertIn('rgba(12, 12, 12, 0.60)', re.sub(r'\\s+', ' ', self.dark))
        self.assertIn('wallpaper supplies all accent color', self.dark.lower())
        self.assertIn('custom/audio', self.waybar)
        self.assertIn('custom/updates', self.waybar)

    def test_fuzzel_and_sddm_theme(self):
        dark = configparser.ConfigParser()
        dark.read_string(read('config/fuzzel/themes/dark.ini'))
        self.assertEqual(dark['colors']['background'], '0f0f0f99')
        self.assertFalse((ROOT / 'config/fuzzel/themes/light.ini').exists())
        self.assertTrue((ROOT/'config/sddm/ouroboros-glass/Main.qml').is_file())
        self.assertTrue((ROOT/'config/sddm/ouroboros-glass/theme.conf').is_file())

    def test_wallpaper_rotation_and_allowed_accent_families(self):
        for family in ('red', 'green', 'cyan', 'blue', 'purple'):
            self.assertIn(f'"{family}"', self.accent_policy)
        self.assertIn('except yellow, orange, brown and pink', self.accent_policy)
        self.assertIn('return hue_family(hue * 360.0)', self.accent_policy)
        self.assertIn('def _family(h):', self.wallpaper)
        self.assertIn('return accent_policy.hue_family(h)', self.wallpaper)
        self.assertIn('ranked[1][1]["weight"] >= ranked[0][1]["weight"] * 0.22', self.wallpaper)
        self.assertIn('mode = "dark"', self.wallpaper)
        self.assertIn('"interval_seconds":60', self.wallpaper.replace(' ', ''))
        self.assertNotIn('accent_override', self.wallpaper)
        self.assertNotIn('set_accent_color', self.wallpaper)
        self.assertIn('fallback_used', self.wallpaper)

    def test_wallpapers_ui_offers_one_minute_default_and_custom_values(self):
        source = read('scripts/wallpaper/app.py')
        self.assertIn('["1 minute", "5 minutes", "10 minutes", "15 minutes", "30 minutes", "1 hour", "Custom"]', source)
        self.assertIn('Gtk.SpinButton.new_with_range(1, 1440, 1)', source)
        self.assertIn('standard = {60: 0, 300: 1, 600: 2, 900: 3, 1800: 4, 3600: 5}', source)

    def test_zsh_and_session_startup(self):
        for token in ('HISTSIZE=10000','SAVEHIST=10000','HIST_IGNORE_DUPS','vcs_info','PROMPT=','fastfetch --logo arch','alias ll=','alias update=','bindkey -e'): self.assertIn(token,self.zsh)
        self.assertIn('restore_current', self.startup)
        self.assertIn('arch-hyprland-waybar.service', self.startup)
        self.assertIn('session-startup.log', self.startup)

    def test_settings_customization_contract_is_documented(self):
        for token in ('dark','wallpaper-derived','keybinding','waybar','hyprland studio','login screen','opacity'): self.assertIn(token,self.m5)
        self.assertIn('Yellow, orange, brown and pink remain prohibited', self.m6)
        self.assertIn('15 minutes', self.m6)
        self.assertIn('random order', self.m6.lower())

    def test_clean_reinstall_runbook_matches_current_storage_and_installer_policy(self):
        runbook = read('docs/qa/clean-reinstall-rehearsal.md')
        version = read('VERSION').strip()
        self.assertIn(f'Ouroboros {version}', runbook)
        self.assertIn('Kingston SA400', runbook)
        self.assertIn('there is no model-specific allowlist', runbook)
        self.assertIn('is mounted at `/mnt/SSD SATA`', runbook)
        self.assertIn(f'Ouroboros {version}', runbook)
        self.assertNotIn('allowlisted for UUID-based mounting only', runbook)
        self.assertIn('proceeds automatically without an additional confirmation prompt', runbook)
        self.assertIn('There is no yes/no installation approval step', runbook)
        self.assertIn('Sudo may still request the account password', runbook)
        self.assertNotIn('Ouroboros 1.0.8', runbook)
        self.assertNotIn('including a volume assigned to `/mnt/storage`', runbook)

    def test_storage_mounts_every_eligible_supported_filesystem(self):
        storage = self.desktop['storage']
        self.assertEqual(storage['automatic_mounting'], 'all-eligible-supported-data-filesystems')
        self.assertNotIn('protected_paths', storage)
        self.assertNotIn('protected_device_models', storage)
        self.assertNotIn('owner_managed_mounts', storage)
        helper = read('scripts/install/discover-data-disks.py')
        self.assertNotIn('PROTECTED_DEVICE_MODEL_TOKENS', helper)
        self.assertNotIn('OWNER_MOUNT_PREFERENCES', helper)
        self.assertIn('os.fchmod(stream.fileno(), stat.S_IMODE(original_metadata.st_mode))', helper)

if __name__ == '__main__': unittest.main()
