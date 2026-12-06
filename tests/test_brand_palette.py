from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "scripts" / "brand_palette.py"
spec = importlib.util.spec_from_file_location("ouroboros_brand_palette", MODULE)
brand_palette = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(brand_palette)


class BrandPaletteTests(unittest.TestCase):
    def setUp(self):
        self.svg = (
            b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
            b'<path fill="#c91e3d" stroke="#e7e8ed" d="M0 0h10v10z"/>'
            b'<circle fill="#090a0c" cx="5" cy="5" r="2"/>'
            b"</svg>"
        )

    def test_recolors_saturated_artwork_and_preserves_silver_and_black(self):
        palette = {"schema": 1, "accent": "#258bd8", "fallback_used": False}
        output = brand_palette.recolor_svg(self.svg, palette).decode("utf-8")
        self.assertIn("#e7e8ed", output)
        self.assertIn("#090a0c", output)
        self.assertNotIn("#c91e3d", output)
        self.assertRegex(output, r'fill="#[0-9a-f]{6}"')

    def test_wallpaper_accent_icons_keep_dark_contrast_and_reject_pink(self):
        cases = (
            (
                {"schema": 1, "accent": "#2864c7", "surface_tint": "#101a33", "mode": "dark", "fallback_used": False},
                True,
            ),
            (
                {"schema": 1, "accent": "#d9349b", "surface_tint": "#1a0e16", "mode": "dark", "fallback_used": False},
                False,
            ),
        )
        for palette, allowed in cases:
            with self.subTest(accent=palette["accent"]):
                output = brand_palette.recolor_svg(self.svg, palette).decode("utf-8")
                color = next(
                    token for token in brand_palette.COLOR_TOKEN.findall(output)
                    if token.lower() not in {"#e7e8ed", "#090a0c"}
                )
                foreground = brand_palette._hex_rgb(color)
                surface = brand_palette._hex_rgb(palette["surface_tint"])
                self.assertGreaterEqual(brand_palette._contrast_ratio(foreground, surface), 3.0)
                import colorsys
                _hue, saturation, _value = colorsys.rgb_to_hsv(*(channel / 255 for channel in foreground))
                if allowed:
                    self.assertGreater(saturation, 0.20)
                else:
                    self.assertLess(saturation, 0.06)

    def test_neutral_wallpaper_uses_silver_toned_accents(self):
        palette = {"schema": 1, "accent": "#929292", "fallback_used": True}
        output = brand_palette.recolor_svg(self.svg, palette).decode("utf-8")
        color = next(
            token for token in brand_palette.COLOR_TOKEN.findall(output)
            if token.lower() not in {"#e7e8ed", "#090a0c"}
        )
        rgb = tuple(int(color[index:index + 2], 16) for index in (1, 3, 5))
        import colorsys
        _hue, saturation, _value = colorsys.rgb_to_hsv(*(channel / 255 for channel in rgb))
        self.assertLess(saturation, 0.20)

    def test_updates_native_and_legacy_theme_copies_from_immutable_templates(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            data_home = home / ".local" / "share"
            roots = (
                data_home / "icons" / brand_palette.ICON_THEME,
                home / ".icons" / brand_palette.ICON_THEME,
            )
            for root in roots:
                templates = root / "templates" / "scalable" / "apps"
                active = root / "scalable" / "apps"
                templates.mkdir(parents=True)
                active.mkdir(parents=True)
                (templates / "test.svg").write_bytes(self.svg)
                (active / "test.svg").write_bytes(self.svg.replace(b"#c91e3d", b"#a10020"))

            palette = {"schema": 1, "accent": "#288bce", "fallback_used": False}
            with patch.dict(os.environ, {"XDG_DATA_HOME": str(data_home)}):
                changed = brand_palette.apply_wallpaper_palette(palette, home=home)

            self.assertTrue(changed)
            for root in roots:
                templates = root / "templates" / "scalable" / "apps" / "test.svg"
                active = root / "scalable" / "apps" / "test.svg"
                self.assertEqual(templates.read_bytes(), self.svg)
                self.assertNotEqual(active.read_bytes(), self.svg)
                self.assertNotIn(b"#c91e3d", active.read_bytes())


    def test_updates_nested_file_place_device_status_and_action_contexts(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            roots = (
                home / ".local/share/icons" / brand_palette.ICON_THEME,
                home / ".icons" / brand_palette.ICON_THEME,
            )
            contexts = ("apps", "mimetypes", "places", "devices", "status", "actions")
            for root in roots:
                for context in contexts:
                    template = root / "templates/scalable" / context / "theme.svg"
                    active = root / "scalable" / context / "theme.svg"
                    template.parent.mkdir(parents=True, exist_ok=True)
                    active.parent.mkdir(parents=True, exist_ok=True)
                    template.write_bytes(self.svg)
                    active.write_bytes(self.svg.replace(b"#c91e3d", b"#a10020"))

            palette = {"schema": 1, "accent": "#b51e3a", "fallback_used": False}
            with patch.dict(os.environ, {"XDG_DATA_HOME": str(home / ".local/share")}):
                changed = brand_palette.apply_wallpaper_palette(palette, home=home)

            self.assertTrue(changed)
            for root in roots:
                for context in contexts:
                    template = root / "templates/scalable" / context / "theme.svg"
                    active = root / "scalable" / context / "theme.svg"
                    self.assertEqual(template.read_bytes(), self.svg)
                    self.assertNotEqual(active.read_bytes(), self.svg)
                    self.assertNotIn(b"#c91e3d", active.read_bytes())


    def test_recolors_master_heraldic_crest_from_immutable_template(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            data_home = home / ".local/share"
            crest_dir = data_home / "ouroboros"
            template = crest_dir / "templates/crest.svg"
            active = crest_dir / "crest.svg"
            template.parent.mkdir(parents=True)
            template.write_bytes(self.svg)
            active.write_bytes(self.svg.replace(b"#c91e3d", b"#a10020"))
            palette = {"schema": 1, "accent": "#2864c7", "fallback_used": False}

            with patch.dict(os.environ, {"XDG_DATA_HOME": str(data_home)}):
                changed = brand_palette.apply_wallpaper_palette(palette, home=home)

            self.assertTrue(changed)
            self.assertEqual(template.read_bytes(), self.svg)
            self.assertNotEqual(active.read_bytes(), self.svg)
            self.assertNotIn(b"#c91e3d", active.read_bytes())

    def test_failed_icon_cache_refresh_removes_only_stale_regular_cache(self):
        with tempfile.TemporaryDirectory() as temporary:
            theme = Path(temporary) / "Ouroboros-Arcana"
            theme.mkdir()
            (theme / "index.theme").write_text(
                "[Icon Theme]\nName=Ouroboros Arcana\n", encoding="utf-8"
            )
            cache = theme / ".icon-theme.cache"
            cache.write_bytes(b"stale cache")
            with patch.object(brand_palette.shutil, "which", return_value=None):
                self.assertFalse(brand_palette._refresh_icon_cache(theme))
            self.assertFalse(cache.exists())

    def test_icon_cache_refresh_refuses_symlink_cache(self):
        with tempfile.TemporaryDirectory() as temporary:
            theme = Path(temporary) / "Ouroboros-Arcana"
            theme.mkdir()
            outside = Path(temporary) / "outside-cache"
            outside.write_bytes(b"do not follow")
            (theme / ".icon-theme.cache").symlink_to(outside)
            with patch.object(brand_palette.shutil, "which", return_value=None):
                with self.assertRaises(brand_palette.BrandPaletteError):
                    brand_palette._refresh_icon_cache(theme)
            self.assertEqual(outside.read_bytes(), b"do not follow")

    def test_missing_icon_theme_is_a_safe_noop(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            with patch.dict(os.environ, {"XDG_DATA_HOME": str(home / ".local/share")}):
                self.assertFalse(
                    brand_palette.apply_wallpaper_palette(
                        {"schema": 1, "accent": "#b9213c", "fallback_used": False},
                        home=home,
                    )
                )

    def test_refuses_a_symlinked_icon_theme(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            outside = Path(temporary) / "outside"
            home.mkdir()
            outside.mkdir()
            icons = home / ".local" / "share" / "icons"
            icons.mkdir(parents=True)
            (icons / brand_palette.ICON_THEME).symlink_to(outside, target_is_directory=True)
            with patch.dict(os.environ, {"XDG_DATA_HOME": str(home / ".local/share")}):
                with self.assertRaises(brand_palette.BrandPaletteError):
                    brand_palette.apply_wallpaper_palette(
                        {"schema": 1, "accent": "#b9213c", "fallback_used": False},
                        home=home,
                    )


if __name__ == "__main__":
    unittest.main()
