from __future__ import annotations

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from control_center import app as control_center_app  # noqa: E402


class VersionedGtk:
    def __init__(self, major: int, minor: int):
        self.major = major
        self.minor = minor

    def get_major_version(self):
        return self.major

    def get_minor_version(self):
        return self.minor


class AdaptiveAccessibilityTests(unittest.TestCase):
    def test_relative_font_sizes_follow_the_inherited_system_font(self):
        css = control_center_app.CSS.decode("utf-8")
        self.assertIn(".app-title { color: #f5f7ff; font-size: 1.35em;", css)
        self.assertIn(".page-title { color: #f4f6ff; font-size: 1.8em;", css)
        self.assertIn(".status-value { color: #edf1fb; font-size: 1.35em;", css)
        for line in css.splitlines():
            if "font-size:" in line:
                self.assertRegex(line, r"font-size:\s*[0-9.]+em")

    def test_current_dark_palette_remains_the_default(self):
        css = control_center_app.CSS.decode("utf-8")
        self.assertIn("window, .app-shell { background: #0b0e16; color: #edf1fb; }", css)
        self.assertIn(".status-card { background: #151c2b;", css)
        self.assertNotIn("@media (prefers-color-scheme:", css)

    def test_gtk_4_19_uses_compatible_base_stylesheet_only(self):
        stylesheet = control_center_app._stylesheet_for_gtk(VersionedGtk(4, 19))
        self.assertEqual(stylesheet, control_center_app.CSS)
        self.assertNotIn(b"prefers-contrast", stylesheet)

    def test_gtk_4_20_enables_light_dark_and_contrast_preferences(self):
        stylesheet = control_center_app._stylesheet_for_gtk(VersionedGtk(4, 20))
        self.assertIn(b"prefers-color-scheme: light", stylesheet)
        self.assertIn(b"prefers-contrast: more", stylesheet)
        self.assertIn(b"and (prefers-color-scheme: light)", stylesheet)
        self.assertIn(b".refresh-button:focus", stylesheet)

    def test_light_palette_preserves_readable_text_and_status_colors(self):
        css = control_center_app.CSS_PREFERENCES.decode("utf-8")
        self.assertIn(".status-card { background: #ffffff; border-color: #c1cada; }", css)
        self.assertIn(".app-title, .page-title, .status-value { color: #182238; }", css)
        self.assertIn(".state-good { color: #087447; }", css)
        self.assertIn(".state-warning { color: #a51e43; }", css)

    def test_high_contrast_adds_structural_borders_and_stronger_focus(self):
        css = control_center_app.CSS_PREFERENCES.decode("utf-8")
        self.assertIn(".status-card { border: 2px solid #f8faff; }", css)
        self.assertIn(".sidebar row:focus, .refresh-button:focus { border: 4px solid #ffffff; }", css)
        self.assertIn(".sidebar row:focus, .refresh-button:focus { border: 4px solid #233fbd; }", css)


    def test_installed_gtk_css_provider_parses_the_versioned_stylesheet(self):
        try:
            import gi
            gi.require_version("Gtk", "4.0")
            from gi.repository import Gtk
        except (ImportError, ValueError):
            self.skipTest("PyGObject/GTK4 is unavailable in this test environment")

        errors = []
        provider = Gtk.CssProvider()
        provider.connect(
            "parsing-error",
            lambda _provider, _section, error: errors.append(str(error)),
        )
        provider.load_from_data(control_center_app._stylesheet_for_gtk(Gtk))
        self.assertEqual(errors, [], "; ".join(errors))


if __name__ == "__main__":
    unittest.main()
