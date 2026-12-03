#!/usr/bin/env python3
"""User-session XDG Settings portal backend for wallpaper-derived accent colors.

This backend implements only the standard Settings portal interface. It mirrors
the GTK portal's common GSettings namespaces and adds
org.freedesktop.appearance/accent-color, preserving color-scheme, contrast and
reduced-motion for applications that use the same portal.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from settings import appearance  # noqa: E402

BUS_NAME = "org.freedesktop.impl.portal.desktop.archhyprland"
OBJECT_PATH = "/org/freedesktop/portal/desktop"
INTERFACE = "org.freedesktop.impl.portal.Settings"
APPEARANCE_NAMESPACE = "org.freedesktop.appearance"
UNSET_ACCENT = (-1.0, -1.0, -1.0)
SCHEMAS = (
    "org.gnome.desktop.a11y",
    "org.gnome.desktop.a11y.interface",
    "org.gnome.desktop.calendar",
    "org.gnome.desktop.input-sources",
    "org.gnome.desktop.interface",
    "org.gnome.desktop.peripherals.mouse",
    "org.gnome.desktop.privacy",
    "org.gnome.desktop.sound",
    "org.gnome.desktop.wm.preferences",
    "org.gnome.settings-daemon.plugins.xsettings",
)
INTROSPECTION_XML = """
<node>
  <interface name="org.freedesktop.impl.portal.Settings">
    <method name="ReadAll">
      <arg name="namespaces" type="as" direction="in"/>
      <arg name="values" type="a{sa{sv}}" direction="out"/>
    </method>
    <method name="Read">
      <arg name="namespace" type="s" direction="in"/>
      <arg name="key" type="s" direction="in"/>
      <arg name="value" type="v" direction="out"/>
    </method>
    <signal name="SettingChanged">
      <arg name="namespace" type="s"/>
      <arg name="key" type="s"/>
      <arg name="value" type="v"/>
    </signal>
    <property name="version" type="u" access="read"/>
  </interface>
</node>
"""


def namespace_matches(namespace: str, patterns: list[str] | tuple[str, ...]) -> bool:
    """Match exact namespaces and the portal's simple wildcard patterns."""
    if not patterns or "" in patterns:
        return True
    return any(
        namespace == pattern
        or (pattern.endswith("*") and namespace.startswith(pattern[:-1]))
        for pattern in patterns
    )


def load_accent_rgb(path: Path | None = None) -> tuple[float, float, float] | None:
    """Load a normalized wallpaper accent as sRGB floats in the [0, 1] range."""
    try:
        palette_path = Path(path) if path is not None else appearance._wallpaper_palette_path()
        if palette_path.is_symlink() or not palette_path.is_file():
            return None
        if palette_path.stat().st_size > 64 * 1024:
            return None
        raw = json.loads(palette_path.read_text(encoding="utf-8"))
        mode = raw.get("mode", "dark") if isinstance(raw, dict) else "dark"
        if mode not in {"light", "dark"}:
            mode = "dark"
        normalized = appearance._wallpaper_palette_for_mode(raw, mode)
        red, green, blue = appearance._hex_rgb(normalized["accent"])
        return (red / 255.0, green / 255.0, blue / 255.0)
    except (
        OSError, UnicodeError, ValueError, TypeError, json.JSONDecodeError,
        appearance.AppearanceError,
    ):
        return None


def register_settings_object(connection, interface_info, backend) -> int:
    """Register Settings callbacks using PyGObject's five-argument API."""
    return connection.register_object(
        OBJECT_PATH,
        interface_info,
        backend._on_method_call,
        backend._on_get_property,
        backend._on_set_property,
    )


def appearance_values(settings: dict[str, Any], accent, GLib) -> dict[str, Any]:
    """Return all standardized appearance keys without altering color-scheme."""
    color_scheme = 0
    interface = settings.get("org.gnome.desktop.interface")
    if interface is not None:
        try:
            color_scheme = int(interface.get_enum("color-scheme"))
        except (TypeError, ValueError, RuntimeError):
            try:
                raw = interface.get_value("color-scheme").unpack()
                color_scheme = {"default": 0, "prefer-dark": 1, "prefer-light": 2}.get(raw, 0)
            except Exception:
                color_scheme = 0

    high_contrast = False
    accessibility = settings.get("org.gnome.desktop.a11y.interface")
    if accessibility is not None:
        try:
            high_contrast = accessibility.get_boolean("high-contrast")
        except (TypeError, ValueError, RuntimeError):
            pass

    reduced_motion = 0
    if interface is not None:
        try:
            reduced_motion = 0 if interface.get_boolean("enable-animations") else 1
        except (TypeError, ValueError, RuntimeError):
            pass

    return {
        "color-scheme": GLib.Variant("u", color_scheme if color_scheme in (0, 1, 2) else 0),
        "contrast": GLib.Variant("u", 1 if high_contrast else 0),
        "accent-color": GLib.Variant("(ddd)", accent if accent is not None else UNSET_ACCENT),
        "reduced-motion": GLib.Variant("u", reduced_motion),
    }


class AccentPortalBackend:
    """GDBus Settings backend, supervised by the user's systemd session."""

    def __init__(self) -> None:
        try:
            import gi
            gi.require_version("Gio", "2.0")
            from gi.repository import Gio, GLib
        except (ImportError, ValueError) as exc:
            raise RuntimeError("PyGObject Gio is required for the accent Settings portal.") from exc

        self.Gio = Gio
        self.GLib = GLib
        self.connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.settings: dict[str, Any] = {}
        schema_source = Gio.SettingsSchemaSource.get_default()
        if schema_source is not None:
            for schema_name in SCHEMAS:
                schema = schema_source.lookup(schema_name, True)
                if schema is None:
                    continue
                setting = Gio.Settings.new_full(schema, None, None)
                self.settings[schema_name] = setting
                setting.connect("changed", self._on_gsettings_changed, schema_name)

        self.last_accent = load_accent_rgb()
        node = Gio.DBusNodeInfo.new_for_xml(INTROSPECTION_XML)
        self.registration_id = register_settings_object(
            self.connection, node.interfaces[0], self
        )
        self.loop = GLib.MainLoop()
        # Export the interface before announcing the D-Bus name. For a Type=dbus
        # systemd unit, acquiring the name marks the backend active and ready.
        self._request_bus_name()
        self.poll_id = GLib.timeout_add_seconds(2, self._poll_palette)

    def _request_bus_name(self) -> None:
        reply = self.connection.call_sync(
            "org.freedesktop.DBus",
            "/org/freedesktop/DBus",
            "org.freedesktop.DBus",
            "RequestName",
            self.GLib.Variant("(su)", (BUS_NAME, 0)),
            self.GLib.VariantType.new("(u)"),
            self.Gio.DBusCallFlags.NONE,
            5000,
            None,
        )
        result = reply.unpack()[0]
        if result != 1:
            raise RuntimeError(f"Could not acquire the accent portal bus name (RequestName={result}).")

    def _appearance_values(self) -> dict[str, Any]:
        return appearance_values(self.settings, self.last_accent, self.GLib)

    def _emit_setting(self, namespace: str, key: str, value) -> None:
        self.connection.emit_signal(
            None,
            OBJECT_PATH,
            INTERFACE,
            "SettingChanged",
            self.GLib.Variant("(ssv)", (namespace, key, value)),
        )

    def _on_gsettings_changed(self, setting, key: str, namespace: str) -> None:
        try:
            value = setting.get_value(key)
            self._emit_setting(namespace, key, value)
            if namespace == "org.gnome.desktop.interface" and key == "color-scheme":
                self._emit_setting(APPEARANCE_NAMESPACE, key, self._appearance_values()["color-scheme"])
            elif namespace == "org.gnome.desktop.a11y.interface" and key == "high-contrast":
                self._emit_setting(APPEARANCE_NAMESPACE, "contrast", self._appearance_values()["contrast"])
            elif namespace == "org.gnome.desktop.interface" and key == "enable-animations":
                self._emit_setting(APPEARANCE_NAMESPACE, "reduced-motion", self._appearance_values()["reduced-motion"])
        except Exception as exc:
            print(f"Could not publish changed desktop setting: {type(exc).__name__}", file=sys.stderr)

    def _poll_palette(self) -> bool:
        current = load_accent_rgb()
        if current != self.last_accent:
            self.last_accent = current
            value = self.GLib.Variant("(ddd)", current if current is not None else UNSET_ACCENT)
            self._emit_setting(APPEARANCE_NAMESPACE, "accent-color", value)
        return True

    def read_all(self, namespaces: list[str]) -> dict[str, dict[str, Any]]:
        result: dict[str, dict[str, Any]] = {}
        for namespace, setting in self.settings.items():
            if not namespace_matches(namespace, namespaces):
                continue
            try:
                result[namespace] = {key: setting.get_value(key) for key in setting.list_keys()}
            except Exception:
                continue
        if namespace_matches(APPEARANCE_NAMESPACE, namespaces):
            result[APPEARANCE_NAMESPACE] = self._appearance_values()
        if namespace_matches("org.gnome.fontconfig", namespaces):
            result["org.gnome.fontconfig"] = {"serial": self.GLib.Variant("i", 0)}
        return result

    def read(self, namespace: str, key: str):
        if namespace == APPEARANCE_NAMESPACE:
            value = self._appearance_values().get(key)
            if value is not None:
                return value
        elif namespace == "org.gnome.fontconfig" and key == "serial":
            return self.GLib.Variant("i", 0)
        else:
            setting = self.settings.get(namespace)
            if setting is not None and key in setting.list_keys():
                return setting.get_value(key)
        raise KeyError(f"Requested setting not found: {namespace}/{key}")

    def _on_method_call(
        self, _connection, _sender, _path, _interface, method, parameters, invocation, *_callback_data
    ) -> None:
        try:
            args = parameters.unpack()
            if method == "ReadAll":
                values = self.read_all(list(args[0]))
                invocation.return_value(self.GLib.Variant("(a{sa{sv}})", (values,)))
            elif method == "Read":
                value = self.read(str(args[0]), str(args[1]))
                invocation.return_value(self.GLib.Variant("(v)", (value,)))
            else:
                invocation.return_dbus_error(
                    "org.freedesktop.portal.Error.NotFound", "Unknown Settings method."
                )
        except KeyError as exc:
            invocation.return_dbus_error("org.freedesktop.portal.Error.NotFound", str(exc))
        except Exception as exc:
            invocation.return_dbus_error(
                "org.freedesktop.portal.Error.Failed",
                f"Settings read failed: {type(exc).__name__}.",
            )

    def _on_get_property(self, _connection, _sender, _path, _interface, prop, *_callback_data):
        if prop == "version":
            return self.GLib.Variant("u", 2)
        return None

    def _on_set_property(self, _connection, _sender, _path, _interface, _prop, _value, *_callback_data):
        return False

    def run(self) -> None:
        self.loop.run()


def main() -> int:
    try:
        AccentPortalBackend().run()
    except Exception as exc:
        print(f"Accent portal backend failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
