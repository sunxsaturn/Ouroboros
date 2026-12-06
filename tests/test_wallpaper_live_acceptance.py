from pathlib import Path
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from settings import appearance, waybar
from wallpaper import engine, session


class WallpaperLiveAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.home = Path(self.temporary.name) / "home"
        self.home.mkdir()
        # These tests use a synthetic HOME but the SDDM snapshot is a
        # system-wide root-owned path. Keep readiness checks hermetic and
        # model an uninstalled snapshot unless a test explicitly supplies one.
        self.sddm_snapshot_patch = patch.object(
            engine, "SDDM_SNAPSHOT_DIR", self.home / "sddm-snapshot"
        )
        self.sddm_snapshot_patch.start()
        self.addCleanup(self.sddm_snapshot_patch.stop)
        self.config = self.home / ".config"
        self.state = self.home / ".local" / "state"
        self.folder = self.home / "Wallpapers"
        self.folder.mkdir()
        self.image = self.folder / "current.png"
        self.image.write_bytes(b"test image")
        self.environment = patch.dict(os.environ, {
            "HOME": str(self.home),
            "XDG_CONFIG_HOME": str(self.config),
            "XDG_STATE_HOME": str(self.state),
        })
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def tearDown(self):
        self.temporary.cleanup()

    def _palette(self):
        return engine.palette_from_pixels([(35, 85, 205)] * 20, "dark", str(self.image.resolve()))

    def _write_consumers(self, palette):
        accent = palette["accent"]
        paths = appearance._user_files()
        config_files = {
            "gtk3_css": f"@define-color accent_bg_color {accent};\n",
            "gtk4_css": f"@define-color accent_bg_color {accent};\n",
            "fuzzel": f"[colors]\nprompt = {accent[1:]}ff\n",
            "swaync": f".notification {{ color: {accent}; }}\n",
            "hyprland_palette": f'active_border = {{ colors = {{"rgba({accent[1:]}ff)"}} }}\n',
            "kitty_config": "include ./arch-hyprland-accent.conf\n",
            "kitty_accent": f"cursor {accent}\ncolor4 {accent}\n",
        }
        for key, content in config_files.items():
            path = paths[key]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        _config, style_path, _state_path = waybar._paths(self.home)
        style_path.parent.mkdir(parents=True, exist_ok=True)
        waybar.apply_wallpaper_palette(palette, home=self.home, reload=False)
        for version in ("qt5ct", "qt6ct"):
            palette_path = appearance._state_file().parent / "generated" / version / "arch-hyprland.conf"
            palette_path.parent.mkdir(parents=True, exist_ok=True)
            palette_path.write_text(f"[ColorScheme]\nactive_colors = #ff{accent[1:]}\n", encoding="utf-8")

    def test_waybar_acceptance_compares_generated_palette_block_not_raw_hex(self):
        palette = self._palette()
        preferences = dict(engine.defaults(), folder=str(self.folder), current=str(self.image), active=False)
        engine.save_preferences(preferences, self.home)
        engine._write(
            engine.palette_path(self.home),
            (json.dumps(palette, sort_keys=True) + "\n").encode("utf-8"),
        )
        self._write_consumers(palette)
        _config, style_path, _state_path = waybar._paths(self.home)
        stylesheet = style_path.read_text(encoding="utf-8")
        self.assertTrue(session._waybar_palette_matches(stylesheet, palette))
        self.assertIn("BEGIN ARCH HYPRLAND WALLPAPER PALETTE", stylesheet)
        with patch.object(engine, "extract_palette", return_value=palette), patch.object(
            session, "_portal_accent_matches", return_value=True
        ):
            ready = session.collect_wallpaper_state(self.home)
        self.assertTrue(ready["consumers"]["Waybar"]["matches_accent"])
        self.assertEqual(ready["status"], "ready")

        marker = "/* BEGIN ARCH HYPRLAND WALLPAPER PALETTE */"
        block_start = stylesheet.index(marker) + len(marker)
        block = stylesheet[block_start:]
        color_marker = "border-color: "
        color_start = block.index(color_marker) + len(color_marker)
        color_end = block.index(";", color_start)
        corrupted_block = block[:color_start] + "#123456" + block[color_end:]
        corrupted = stylesheet[:block_start] + corrupted_block
        self.assertNotEqual(corrupted, stylesheet)
        style_path.write_text(corrupted, encoding="utf-8")
        with patch.object(engine, "extract_palette", return_value=palette), patch.object(
            session, "_portal_accent_matches", return_value=True
        ):
            stale = session.collect_wallpaper_state(self.home)
        self.assertFalse(stale["consumers"]["Waybar"]["matches_accent"])
        self.assertEqual(stale["status"], "needs_attention")
        self.assertIn(
            "Waybar does not match the saved desktop accent in its managed configuration.",
            stale["blockers"],
        )
    def test_live_state_check_is_read_only_and_checks_image_and_saved_palette_consumers(self):
        palette = self._palette()
        self.image_time = self.image.stat().st_mtime_ns
        preferences = dict(
            engine.defaults(),
            folder=str(self.folder),
            current=str(self.image),
            active=False,
            next_change=0,
        )
        engine.save_preferences(preferences, self.home)
        engine._write(
            engine.palette_path(self.home),
            (json.dumps(palette, sort_keys=True) + "\n").encode("utf-8"),
        )
        self._write_consumers(palette)
        prefs_path = engine.preferences_path(self.home)
        palette_path = engine.palette_path(self.home)
        prefs_before = prefs_path.read_bytes()
        palette_before = palette_path.read_bytes()
        with patch.object(engine, "extract_palette", return_value=palette), patch.object(
            session, "_portal_accent_matches", return_value=True
        ):
            result = session.collect_wallpaper_state(self.home)
        self.assertTrue(result["read_only"])
        self.assertEqual(result["status"], "ready")
        self.assertTrue(result["folder_available"])
        self.assertEqual(result["image_count"], 1)
        self.assertTrue(result["current_image_available"])
        self.assertTrue(result["image_decodes"])
        self.assertTrue(result["saved_desktop_palette_available"])
        self.assertTrue(result["accent_hues_allowed"])
        self.assertFalse(result["consumers"]["SDDM (next boot)"]["required"])
        self.assertTrue(all(
            not item.get("required", True) or item["matches_accent"]
            for item in result["consumers"].values()
        ))
        self.assertEqual(prefs_path.read_bytes(), prefs_before)
        self.assertEqual(palette_path.read_bytes(), palette_before)
        self.assertEqual(self.image.stat().st_mtime_ns, self.image_time)

    def test_saved_palette_remains_valid_when_the_current_wallpaper_changes(self):
        saved_palette = self._palette()
        next_image = self.folder / "rotated.png"
        next_image.write_bytes(b"different wallpaper")
        preferences = dict(
            engine.defaults(),
            folder=str(self.folder),
            current=str(next_image),
            active=False,
            next_change=0,
        )
        engine.save_preferences(preferences, self.home)
        engine._write(
            engine.palette_path(self.home),
            (json.dumps(saved_palette, sort_keys=True) + "\n").encode("utf-8"),
        )
        self._write_consumers(saved_palette)
        next_palette = engine.palette_from_pixels(
            [(185, 35, 65)] * 20, "dark", str(next_image.resolve())
        )
        self.assertNotEqual(next_palette["accent"], saved_palette["accent"])

        with patch.object(engine, "extract_palette", return_value=next_palette), patch.object(
            session, "_portal_accent_matches", return_value=True
        ):
            result = session.collect_wallpaper_state(self.home)

        self.assertTrue(result["image_decodes"])
        self.assertTrue(result["saved_desktop_palette_available"])
        self.assertTrue(result["accent_hues_allowed"])
        self.assertNotIn("palette_matches_current_image", result)
        self.assertEqual(result["status"], "ready")
        self.assertTrue(all(
            not item.get("required", True) or item["matches_accent"]
            for item in result["consumers"].values()
        ))

    def test_portal_acceptance_verifies_user_backend_and_live_saved_desktop_accent(self):
        accent = self._palette()["accent"]
        data_home = self.home / ".local/share"
        config_home = self.config
        descriptor = data_home / "xdg-desktop-portal/portals/archhyprland.portal"
        service = data_home / "dbus-1/services/org.freedesktop.impl.portal.desktop.archhyprland.service"
        portal_config = config_home / "xdg-desktop-portal/hyprland-portals.conf"
        dropin = config_home / "systemd/user/xdg-desktop-portal.service.d/20-arch-hyprland-accent.conf"
        for path in (descriptor, service, portal_config, dropin):
            path.parent.mkdir(parents=True, exist_ok=True)
        descriptor.write_text(
            "[portal]\nDBusName=org.freedesktop.impl.portal.desktop.archhyprland\n"
            "Interfaces=org.freedesktop.impl.portal.Settings\n",
            encoding="utf-8",
        )
        service.write_text("Exec=python accent_portal.py\n", encoding="utf-8")
        portal_config.write_text(
            "[preferred]\norg.freedesktop.impl.portal.Settings=archhyprland;gtk;\n",
            encoding="utf-8",
        )
        dropin.write_text(
            '[Service]\nEnvironment="XDG_DATA_DIRS=' + str(data_home)
            + ':/usr/local/share:/usr/share"\n',
            encoding="utf-8",
        )
        red, green, blue = appearance._hex_rgb(accent)
        output = f"(<({red / 255:.8f}, {green / 255:.8f}, {blue / 255:.8f})>,)"
        with patch.object(session, "_command", return_value=(output, None)):
            self.assertTrue(session._portal_accent_matches(accent, self.home))
            self.assertFalse(session._portal_accent_matches("#b52b50", self.home))

    def test_missing_folder_is_reported_without_persisting_a_pause(self):
        preferences = dict(engine.defaults(), folder=str(self.folder), active=True, next_change=900)
        engine.save_preferences(preferences, self.home)
        state_path = engine.preferences_path(self.home)
        before = state_path.read_bytes()
        self.folder.rename(self.home / "Wallpapers-offline")
        result = session.collect_wallpaper_state(self.home)
        self.assertEqual(result["status"], "folder_unavailable")
        self.assertEqual(state_path.read_bytes(), before)


    def test_neutral_saved_palette_fallback_is_accepted_by_read_only_live_check(self):
        palette = engine.palette_from_pixels([(255, 220, 0)] * 20, "dark", str(self.image.resolve()))
        self.assertTrue(palette["fallback_used"])
        preferences = dict(engine.defaults(), folder=str(self.folder), current=str(self.image))
        engine.save_preferences(preferences, self.home)
        engine._write(
            engine.palette_path(self.home),
            (json.dumps(palette, sort_keys=True) + "\n").encode("utf-8"),
        )
        self._write_consumers(palette)
        with patch.object(engine, "extract_palette", return_value=palette), patch.object(
            session, "_portal_accent_matches", return_value=True
        ):
            result = session.collect_wallpaper_state(self.home)
        self.assertTrue(result["read_only"])
        self.assertTrue(result["saved_desktop_palette_available"])
        self.assertTrue(result["accent_hues_allowed"])
        self.assertEqual(result["status"], "ready")
        self.assertTrue(all(
            not item.get("required", True) or item["matches_accent"]
            for item in result["consumers"].values()
        ))

    def test_prohibited_palette_is_reported_and_not_accepted(self):
        palette = self._palette()
        palette["accent"] = "#e0a020"
        preferences = dict(engine.defaults(), folder=str(self.folder), current=str(self.image))
        engine.save_preferences(preferences, self.home)
        engine._write(engine.palette_path(self.home), (json.dumps(palette) + "\n").encode())
        with patch.object(engine, "extract_palette", return_value=palette):
            result = session.collect_wallpaper_state(self.home)
        self.assertFalse(result["accent_hues_allowed"])
        self.assertNotEqual(result["status"], "ready")


if __name__ == "__main__":
    unittest.main()
