#!/usr/bin/env python3
"""GTK4 user-level Customization window for appearance and audio routing."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from customization import appearance, audio  # noqa: E402


CSS = """
window, .customization-shell { background: @theme_bg_color; color: @theme_fg_color; }
.title-2 { color: @theme_fg_color; font-weight: 700; }
button { border-radius: 9px; min-height: 36px; padding: 5px 12px; }
button:focus { outline: 2px solid #7567d6; outline-offset: 2px; }
dropdown, combobox { border-radius: 8px; }
separator { background: alpha(@theme_fg_color, 0.18); }
.dim-label { color: alpha(@theme_fg_color, 0.72); }
"""


def _gtk():
    try:
        import gi
        gi.require_version("Gtk", "4.0")
        from gi.repository import Gio, Gtk
    except (ImportError, ValueError) as exc:
        raise RuntimeError("GTK4 and python-gobject are required for Customization.") from exc
    return Gio, Gtk


class CustomizationApplication:
    def __init__(self):
        self.Gio, self.Gtk = _gtk()
        self.app = self.Gtk.Application(
            application_id="org.archhyprland.Customization",
            flags=self.Gio.ApplicationFlags.DEFAULT_FLAGS,
        )
        self.window = None
        self.output_devices = []
        self.input_devices = []
        self.output_dropdown = None
        self.input_dropdown = None
        self.appearance_dropdown = None
        self.status = None
        self.css_provider = None
        self.app.connect("activate", self.activate)

    def Gdk_display(self):
        from gi.repository import Gdk
        display = Gdk.Display.get_default()
        if display is None:
            raise RuntimeError("No active Wayland display is available.")
        return display

    def _label(self, text: str, title: bool = False):
        label = self.Gtk.Label(label=text, xalign=0, wrap=True)
        label.set_selectable(True)
        if title:
            label.add_css_class("title-2")
        return label

    def _button(self, text: str, callback):
        button = self.Gtk.Button(label=text)
        button.connect("clicked", callback)
        button.set_halign(self.Gtk.Align.START)
        return button

    def _update_status(self, text: str):
        if self.status is not None:
            self.status.set_text(text)

    def activate(self, _app):
        Gtk = self.Gtk
        self.window = Gtk.ApplicationWindow(application=self.app)
        self.window.set_title("Arch Hyprland Customization")
        self.window.set_default_size(720, 620)

        display = self.Gdk_display()
        provider = Gtk.CssProvider()
        provider.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(
            display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        self.css_provider = provider

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        root.add_css_class("customization-shell")
        root.set_margin_top(24)
        root.set_margin_bottom(24)
        root.set_margin_start(28)
        root.set_margin_end(28)

        header = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        header.append(self._label("Customization", True))
        header.append(self._label("One place for desktop appearance and live audio device routing."))
        root.append(header)

        appearance_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        appearance_box.append(self._label("Application appearance", True))
        appearance_box.append(self._label("System follows the desktop preference; Light and Dark request a global color scheme."))
        self.appearance_dropdown = Gtk.DropDown.new_from_strings(["System", "Light", "Dark"])
        current = appearance.get_mode()
        self.appearance_dropdown.set_selected({"system": 0, "light": 1, "dark": 2}[current])
        appearance_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        appearance_row.append(self.appearance_dropdown)
        appearance_row.append(self._button("Apply appearance", self.apply_appearance))
        appearance_box.append(appearance_row)
        root.append(appearance_box)

        root.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

        audio_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        audio_box.append(self._label("Audio devices", True))
        audio_box.append(self._label("Switch the default playback output and microphone/input immediately through WirePlumber."))
        output_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        output_row.append(self._label("Playback output"))
        self.output_dropdown = Gtk.DropDown.new_from_strings(["Loading…"])
        self.output_dropdown.set_hexpand(True)
        output_row.append(self.output_dropdown)
        output_row.append(self._button("Set output", self.apply_output))
        audio_box.append(output_row)

        input_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        input_row.append(self._label("Microphone / input"))
        self.input_dropdown = Gtk.DropDown.new_from_strings(["Loading…"])
        self.input_dropdown.set_hexpand(True)
        input_row.append(self.input_dropdown)
        input_row.append(self._button("Set input", self.apply_input))
        audio_box.append(input_row)
        audio_box.append(self._button("Refresh audio devices", self.refresh_audio))
        root.append(audio_box)

        root.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        root.append(self._label(
            "Compatibility note: GTK, Qt, Flatpak and Electron applications follow the system setting only when they support it. Some applications need restarting or have their own theme controls."
        ))
        self.status = Gtk.Label(label="", xalign=0, wrap=True)
        self.status.add_css_class("dim-label")
        root.append(self.status)

        scroll = Gtk.ScrolledWindow()
        scroll.set_child(root)
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.window.set_child(scroll)
        self.refresh_audio()
        portal = appearance.get_portal_color_scheme()
        self._update_status(f"Current appearance: {current}. XDG portal color-scheme: {portal if portal is not None else 'not readable'}.")
        self.window.present()

    def apply_appearance(self, *_args):
        selected = self.appearance_dropdown.get_selected()
        mode = ("system", "light", "dark")[selected] if selected < 3 else "system"
        try:
            result = appearance.set_mode(mode)
            portal = result["portal"]
            self._update_status(
                f"Appearance set to {mode}. Portal reports {portal if portal is not None else 'unavailable'}. Restart apps that do not update live."
            )
        except (appearance.AppearanceError, OSError, ValueError) as exc:
            self._update_status(f"Appearance update failed: {exc}")

    def refresh_audio(self):
        try:
            self.output_devices = audio.list_devices("output")
            self.input_devices = audio.list_devices("input")
            self._fill_dropdown(self.output_dropdown, self.output_devices)
            self._fill_dropdown(self.input_dropdown, self.input_devices)
            self._update_status("Audio device list refreshed.")
        except (audio.AudioControlError, ValueError) as exc:
            self.output_devices = []
            self.input_devices = []
            self._fill_dropdown(self.output_dropdown, [])
            self._fill_dropdown(self.input_dropdown, [])
            self._update_status(f"Audio service unavailable: {exc}")

    def _fill_dropdown(self, dropdown, devices):
        Gtk = self.Gtk
        if not devices:
            dropdown.set_model(Gtk.StringList.new(["No device available"]))
            dropdown.set_selected(0)
            return
        dropdown.set_model(Gtk.StringList.new([
            f"{'Default · ' if device.is_default else ''}{device.name}  (#{device.object_id})"
            for device in devices
        ]))
        selected = next((i for i, device in enumerate(devices) if device.is_default), 0)
        dropdown.set_selected(selected)

    def apply_output(self, *_args):
        self._apply_device("output", self.output_dropdown, self.output_devices)

    def apply_input(self, *_args):
        self._apply_device("input", self.input_dropdown, self.input_devices)

    def _apply_device(self, kind, dropdown, devices):
        selected = dropdown.get_selected()
        if selected >= len(devices):
            self._update_status("No audio device is available for that direction.")
            return
        device = devices[selected]
        try:
            audio.set_default_device(kind, device.object_id)
            self._update_status(f"Default {kind} changed to {device.name}.")
            self.refresh_audio()
        except (audio.AudioControlError, ValueError) as exc:
            self._update_status(f"Could not change {kind}: {exc}")
            self.refresh_audio()

    def run(self):
        return self.app.run([])


def main() -> int:
    try:
        app = CustomizationApplication()
        return app.run()
    except RuntimeError as exc:
        print(f"Customization could not start: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
