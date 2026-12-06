from pathlib import Path
import json
import inspect
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from settings import accent_portal, appearance  # noqa: E402


class AccentPortalTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.palette_path = Path(self.temporary.name) / "wallpaper-palette.json"

    def tearDown(self):
        self.temporary.cleanup()

    def palette(self, accent="#285ec7", secondary="#7556b5", fallback=False):
        return {
            "schema": 1,
            "source": "/home/test/Wallpapers/current.png",
            "mode": "dark",
            "accent": accent,
            "secondary": secondary,
            "fallback_used": fallback,
        }

    def write(self, palette):
        self.palette_path.write_text(json.dumps(palette), encoding="utf-8")

    def test_register_object_uses_pygi_five_argument_signature(self):
        class Connection:
            def register_object(
                self, object_path, interface_info, method_call_closure=None,
                get_property_closure=None, set_property_closure=None,
            ):
                self.arguments = (
                    object_path, interface_info, method_call_closure,
                    get_property_closure, set_property_closure,
                )
                return 23

        class Backend:
            _on_method_call = lambda self: None
            _on_get_property = lambda self: None
            _on_set_property = lambda self: None

        connection = Connection()
        backend = Backend()
        self.assertEqual(
            accent_portal.register_settings_object(connection, "interface-info", backend),
            23,
        )
        self.assertEqual(len(connection.arguments), 5)
        self.assertEqual(connection.arguments[:2], (
            accent_portal.OBJECT_PATH, "interface-info",
        ))
        self.assertEqual(connection.arguments[2], backend._on_method_call)
        self.assertEqual(connection.arguments[3], backend._on_get_property)
        self.assertEqual(connection.arguments[4], backend._on_set_property)

    def test_gio_callbacks_accept_optional_pygi_error_and_user_data_arguments(self):
        callbacks = (
            accent_portal.AccentPortalBackend._on_method_call,
            accent_portal.AccentPortalBackend._on_get_property,
            accent_portal.AccentPortalBackend._on_set_property,
        )
        for callback in callbacks:
            parameters = tuple(inspect.signature(callback).parameters.values())
            self.assertEqual(parameters[-1].kind, inspect.Parameter.VAR_POSITIONAL)

    def test_accent_is_published_as_exact_srgb_components(self):
        self.write(self.palette())
        expected = appearance._hex_rgb("#285ec7")
        self.assertEqual(
            accent_portal.load_accent_rgb(self.palette_path),
            tuple(channel / 255.0 for channel in expected),
        )

    def test_image_derived_grayscale_fallback_is_published_unchanged(self):
        self.write(self.palette("#a0a0a0", "#a8a8a8", fallback=True))
        self.assertEqual(
            accent_portal.load_accent_rgb(self.palette_path),
            (160 / 255.0, 160 / 255.0, 160 / 255.0),
        )

    def test_prohibited_wallpaper_hues_become_neutral_before_publication(self):
        self.write(self.palette("#e0a020", "#c06020"))
        value = accent_portal.load_accent_rgb(self.palette_path)
        self.assertIsNotNone(value)
        self.assertAlmostEqual(value[0], value[1])
        self.assertAlmostEqual(value[1], value[2])

    def test_invalid_oversized_and_symlinked_palette_sources_are_unset(self):
        self.palette_path.write_text("{broken", encoding="utf-8")
        self.assertIsNone(accent_portal.load_accent_rgb(self.palette_path))
        self.palette_path.write_text(" " * (64 * 1024 + 1), encoding="utf-8")
        self.assertIsNone(accent_portal.load_accent_rgb(self.palette_path))
        target = Path(self.temporary.name) / "target.json"
        self.palette_path.unlink()
        self.palette_path.symlink_to(target)
        self.assertIsNone(accent_portal.load_accent_rgb(self.palette_path))

    def test_appearance_values_publish_accent_without_changing_color_scheme(self):
        class Variant:
            def __init__(self, signature, value):
                self.signature = signature
                self.value = value

            def unpack(self):
                return self.value

        class GLib:
            @staticmethod
            def Variant(signature, value):
                return Variant(signature, value)

        class Interface:
            def get_enum(self, key):
                return 1

            def get_boolean(self, key):
                return False

        class Accessibility:
            def get_boolean(self, key):
                return True

        values = accent_portal.appearance_values(
            {
                "org.gnome.desktop.interface": Interface(),
                "org.gnome.desktop.a11y.interface": Accessibility(),
            },
            (40 / 255.0, 90 / 255.0, 200 / 255.0),
            GLib,
        )
        self.assertEqual(values["color-scheme"].unpack(), 1)
        self.assertEqual(values["contrast"].unpack(), 1)
        self.assertEqual(values["accent-color"].signature, "(ddd)")
        self.assertEqual(values["accent-color"].unpack(), (40 / 255.0, 90 / 255.0, 200 / 255.0))
        self.assertEqual(values["reduced-motion"].unpack(), 1)


    def test_palette_poll_emits_standard_setting_changed_signal(self):
        initial = (20 / 255.0, 40 / 255.0, 60 / 255.0)
        updated = (40 / 255.0, 90 / 255.0, 200 / 255.0)

        class Connection:
            def __init__(self):
                self.emitted = []

            def emit_signal(self, *args):
                self.emitted.append(args)

        class GLib:
            @staticmethod
            def Variant(signature, value):
                return (signature, value)

        backend = object.__new__(accent_portal.AccentPortalBackend)
        backend.last_accent = initial
        backend.connection = Connection()
        backend.GLib = GLib

        from unittest.mock import patch
        with patch.object(accent_portal, "load_accent_rgb", return_value=updated):
            self.assertTrue(backend._poll_palette())

        self.assertEqual(backend.last_accent, updated)
        self.assertEqual(len(backend.connection.emitted), 1)
        signal = backend.connection.emitted[0]
        self.assertEqual(signal[1], accent_portal.OBJECT_PATH)
        self.assertEqual(signal[2], accent_portal.INTERFACE)
        self.assertEqual(signal[3], "SettingChanged")
        payload = signal[4][1]
        self.assertEqual(payload[0], "org.freedesktop.appearance")
        self.assertEqual(payload[1], "accent-color")
        self.assertEqual(payload[2], ("(ddd)", updated))

    def test_namespace_matching_supports_exact_and_glob_patterns(self):
        self.assertTrue(accent_portal.namespace_matches("org.freedesktop.appearance", []))
        self.assertTrue(accent_portal.namespace_matches("org.freedesktop.appearance", [""]))
        self.assertTrue(accent_portal.namespace_matches("org.freedesktop.appearance", ["org.freedesktop.*"]))
        self.assertTrue(accent_portal.namespace_matches("org.freedesktop.appearance", ["org.freedesktop.appearance"]))
        self.assertFalse(accent_portal.namespace_matches("org.freedesktop.portal", ["org.freedesktop.appearance"]))
        self.assertFalse(accent_portal.namespace_matches("org.freedesktop.portal", ["org.freedesktop.appear*"]))


if __name__ == "__main__":
    unittest.main()
