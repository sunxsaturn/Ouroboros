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
        control_center_app._load_stylesheet(
            provider, control_center_app._stylesheet_for_gtk(Gtk)
        )
        self.assertEqual(errors, [], "; ".join(errors))

        if Gtk.get_major_version() > 4 or (
            Gtk.get_major_version() == 4 and Gtk.get_minor_version() >= 20
        ):
            settings = FakeSettings(
                Gtk.InterfaceColorScheme.UNSUPPORTED,
                Gtk.InterfaceContrast.UNSUPPORTED,
            )
            control_center_app._apply_system_preferences(Gtk, provider, settings)
            self.assertEqual(
                provider.get_property("prefers-color-scheme"),
                Gtk.InterfaceColorScheme.DARK,
            )
            self.assertEqual(
                provider.get_property("prefers-contrast"),
                Gtk.InterfaceContrast.NO_PREFERENCE,
            )

            settings.change(
                "gtk-interface-color-scheme", Gtk.InterfaceColorScheme.LIGHT
            )
            settings.change(
                "gtk-interface-contrast", Gtk.InterfaceContrast.MORE
            )
            self.assertEqual(
                provider.get_property("prefers-color-scheme"),
                Gtk.InterfaceColorScheme.LIGHT,
            )
            self.assertEqual(
                provider.get_property("prefers-contrast"),
                Gtk.InterfaceContrast.MORE,
            )


class FakeSettings:
    def __init__(self, scheme, contrast):
        self.values = {
            "gtk-interface-color-scheme": scheme,
            "gtk-interface-contrast": contrast,
        }
        self.handlers = {}

    def get_property(self, name):
        return self.values[name]

    def connect(self, signal, callback):
        self.handlers.setdefault(signal, []).append(callback)

    def change(self, name, value):
        self.values[name] = value
        signal = f"notify::{name}"
        for callback in self.handlers.get(signal, ()):
            callback(self, None)


class FakeProvider:
    def __init__(self):
        self.values = {}

    def set_property(self, name, value):
        self.values[name] = value


class PreferenceGtk(VersionedGtk):
    InterfaceColorScheme = type(
        "InterfaceColorScheme",
        (),
        {"DARK": "dark", "LIGHT": "light"},
    )
    InterfaceContrast = type(
        "InterfaceContrast",
        (),
        {"NO_PREFERENCE": "normal", "MORE": "more"},
    )

    def __init__(self, major, minor, settings):
        super().__init__(major, minor)
        self.Settings = type("Settings", (), {"get_default": staticmethod(lambda: settings)})


class SystemPreferenceBridgeTests(unittest.TestCase):
    def test_unspecified_system_preferences_keep_the_default_dark_appearance(self):
        settings = FakeSettings("unsupported", "unsupported")
        provider = FakeProvider()
        gtk = PreferenceGtk(4, 20, settings)

        retained = control_center_app._apply_system_preferences(gtk, provider)

        self.assertIs(retained, settings)
        self.assertEqual(provider.values["prefers-color-scheme"], "dark")
        self.assertEqual(provider.values["prefers-contrast"], "normal")
        self.assertIn("notify::gtk-interface-color-scheme", settings.handlers)
        self.assertIn("notify::gtk-interface-contrast", settings.handlers)

    def test_explicit_light_preference_is_forwarded_to_css_provider(self):
        gtk_type = PreferenceGtk.InterfaceColorScheme
        settings = FakeSettings(gtk_type.LIGHT, "unsupported")
        provider = FakeProvider()

        control_center_app._apply_system_preferences(
            PreferenceGtk(4, 20, settings), provider
        )

        self.assertEqual(provider.values["prefers-color-scheme"], gtk_type.LIGHT)
        self.assertEqual(provider.values["prefers-contrast"], "normal")

    def test_explicit_high_contrast_preference_is_forwarded_to_css_provider(self):
        contrast_type = PreferenceGtk.InterfaceContrast
        settings = FakeSettings("unsupported", contrast_type.MORE)
        provider = FakeProvider()

        control_center_app._apply_system_preferences(
            PreferenceGtk(4, 20, settings), provider
        )

        self.assertEqual(provider.values["prefers-color-scheme"], "dark")
        self.assertEqual(provider.values["prefers-contrast"], contrast_type.MORE)

    def test_preference_changes_update_the_stylesheet_provider_live(self):
        scheme_type = PreferenceGtk.InterfaceColorScheme
        contrast_type = PreferenceGtk.InterfaceContrast
        settings = FakeSettings("unsupported", "unsupported")
        provider = FakeProvider()

        control_center_app._apply_system_preferences(
            PreferenceGtk(4, 20, settings), provider
        )
        settings.change("gtk-interface-color-scheme", scheme_type.LIGHT)
        settings.change("gtk-interface-contrast", contrast_type.MORE)

        self.assertEqual(provider.values["prefers-color-scheme"], scheme_type.LIGHT)
        self.assertEqual(provider.values["prefers-contrast"], contrast_type.MORE)

        settings.change("gtk-interface-color-scheme", scheme_type.DARK)
        settings.change("gtk-interface-contrast", "unsupported")
        self.assertEqual(provider.values["prefers-color-scheme"], scheme_type.DARK)
        self.assertEqual(provider.values["prefers-contrast"], contrast_type.NO_PREFERENCE)

    def test_older_gtk_does_not_attempt_to_read_new_system_properties(self):
        settings = FakeSettings("unsupported", "unsupported")
        provider = FakeProvider()
        retained = control_center_app._apply_system_preferences(
            PreferenceGtk(4, 19, settings), provider
        )
        self.assertIsNone(retained)
        self.assertEqual(provider.values, {})



class PreviewThemeTests(unittest.TestCase):
    def test_preview_high_contrast_overrides_only_the_css_provider(self):
        settings = FakeSettings("unsupported", "unsupported")
        provider = FakeProvider()
        gtk = PreferenceGtk(4, 20, settings)

        control_center_app._apply_system_preferences(
            gtk, provider, settings, listen_for_changes=False
        )
        control_center_app._apply_preview_theme(
            gtk, provider, preview_high_contrast=True
        )

        self.assertEqual(
            provider.values["prefers-color-scheme"],
            PreferenceGtk.InterfaceColorScheme.DARK,
        )
        self.assertEqual(
            provider.values["prefers-contrast"],
            PreferenceGtk.InterfaceContrast.MORE,
        )
        self.assertEqual(settings.values["gtk-interface-color-scheme"], "unsupported")
        self.assertEqual(settings.values["gtk-interface-contrast"], "unsupported")
        self.assertEqual(settings.handlers, {})

    def test_preview_light_high_contrast_sets_both_preferences(self):
        settings = FakeSettings("unsupported", "unsupported")
        provider = FakeProvider()
        gtk = PreferenceGtk(4, 20, settings)

        control_center_app._apply_system_preferences(
            gtk, provider, settings, listen_for_changes=False
        )
        control_center_app._apply_preview_theme(
            gtk,
            provider,
            preview_light=True,
            preview_high_contrast=True,
        )

        self.assertEqual(
            provider.values["prefers-color-scheme"],
            PreferenceGtk.InterfaceColorScheme.LIGHT,
        )
        self.assertEqual(
            provider.values["prefers-contrast"],
            PreferenceGtk.InterfaceContrast.MORE,
        )
        self.assertEqual(settings.values["gtk-interface-color-scheme"], "unsupported")
        self.assertEqual(settings.values["gtk-interface-contrast"], "unsupported")
        self.assertEqual(settings.handlers, {})

    def test_preview_light_overrides_only_the_css_provider(self):
        settings = FakeSettings("unsupported", "unsupported")
        provider = FakeProvider()
        gtk = PreferenceGtk(4, 20, settings)

        control_center_app._apply_system_preferences(
            gtk, provider, settings, listen_for_changes=False
        )
        control_center_app._apply_preview_theme(gtk, provider, preview_light=True)

        self.assertEqual(
            provider.values["prefers-color-scheme"],
            PreferenceGtk.InterfaceColorScheme.LIGHT,
        )
        self.assertEqual(provider.values["prefers-contrast"], "normal")
        self.assertEqual(settings.values["gtk-interface-color-scheme"], "unsupported")
        self.assertEqual(settings.values["gtk-interface-contrast"], "unsupported")
        self.assertEqual(settings.handlers, {})

    def test_preview_light_is_a_no_op_when_not_requested(self):
        provider = FakeProvider()
        control_center_app._apply_preview_theme(
            PreferenceGtk(4, 20, None), provider, preview_light=False
        )
        self.assertEqual(provider.values, {})

    def test_preview_light_fails_closed_on_older_gtk(self):
        provider = FakeProvider()
        with self.assertRaisesRegex(RuntimeError, "GTK 4.20 or newer"):
            control_center_app._apply_preview_theme(
                PreferenceGtk(4, 19, None), provider, preview_light=True
            )
        self.assertEqual(provider.values, {})

    def test_preview_high_contrast_fails_closed_on_older_gtk(self):
        provider = FakeProvider()
        with self.assertRaisesRegex(RuntimeError, "GTK 4.20 or newer"):
            control_center_app._apply_preview_theme(
                PreferenceGtk(4, 19, None),
                provider,
                preview_high_contrast=True,
            )
        self.assertEqual(provider.values, {})




class FakeAccessibleWidget:
    def __init__(self):
        self.properties = {}
        self.announcements = []

    def update_property(self, properties, values):
        self.properties.update(zip(properties, values))

    def announce(self, message, priority):
        self.announcements.append((message, priority))


class AccessibleGtk(VersionedGtk):
    AccessibleProperty = type(
        "AccessibleProperty",
        (),
        {"KEY_SHORTCUTS": "key-shortcuts"},
    )
    AccessibleAnnouncementPriority = type(
        "AccessibleAnnouncementPriority",
        (),
        {"MEDIUM": "medium"},
    )


class AssistiveTechnologyTests(unittest.TestCase):
    def test_refresh_shortcut_is_exposed_as_accessible_metadata(self):
        widget = FakeAccessibleWidget()
        gtk = AccessibleGtk(4, 20)

        updated = control_center_app._update_accessible_properties(
            widget, gtk, {"KEY_SHORTCUTS": "Control+R"}
        )

        self.assertTrue(updated)
        self.assertEqual(widget.properties, {"key-shortcuts": "Control+R"})

    def test_accessible_property_helper_skips_unavailable_bindings(self):
        widget = object()
        gtk = VersionedGtk(4, 20)

        updated = control_center_app._update_accessible_properties(
            widget, gtk, {"KEY_SHORTCUTS": "Control+R"}
        )

        self.assertFalse(updated)

    def test_refresh_announcement_uses_medium_priority_on_gtk_4_14_plus(self):
        widget = FakeAccessibleWidget()
        gtk = AccessibleGtk(4, 14)
        message = "Status refresh complete. 12 status items updated."

        announced = control_center_app._announce_accessible(widget, gtk, message)

        self.assertTrue(announced)
        self.assertEqual(widget.announcements, [(message, "medium")])

    def test_refresh_announcement_fails_closed_before_gtk_4_14(self):
        widget = FakeAccessibleWidget()
        gtk = AccessibleGtk(4, 13)

        announced = control_center_app._announce_accessible(
            widget, gtk, "Status refresh complete."
        )

        self.assertFalse(announced)
        self.assertEqual(widget.announcements, [])


if __name__ == "__main__":
    unittest.main()
