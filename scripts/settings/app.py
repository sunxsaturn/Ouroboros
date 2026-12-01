#!/usr/bin/env python3
"""GTK4 user-level Settings application for the Arch Hyprland desktop."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from settings import appearance, audio, navigation  # noqa: E402


CSS = """
window, .settings-shell { background: @theme_bg_color; color: @theme_fg_color; }
.settings-sidebar { background: alpha(@theme_fg_color, 0.035); border-right: 1px solid alpha(@theme_fg_color, 0.12); }
.settings-brand { font-weight: 800; letter-spacing: 0.08em; }
.settings-subtitle { color: alpha(@theme_fg_color, 0.68); }
.settings-card { background: alpha(@theme_fg_color, 0.045); border: 1px solid alpha(@theme_fg_color, 0.14); border-radius: 14px; padding: 18px; }
.settings-status { color: alpha(@theme_fg_color, 0.72); }
.title-2 { color: @theme_fg_color; font-weight: 750; }
button { border-radius: 9px; min-height: 36px; padding: 5px 12px; }
button:focus, row:focus { outline: 2px solid #7567d6; outline-offset: 2px; }
dropdown, combobox { border-radius: 8px; }
separator { background: alpha(@theme_fg_color, 0.18); }
.dim-label { color: alpha(@theme_fg_color, 0.72); }
stacksidebar row { border-radius: 9px; margin: 2px 6px; padding: 5px; }
stacksidebar row:selected { background: alpha(@theme_selected_bg_color, 0.28); }
"""


def _gtk():
    try:
        import gi
        gi.require_version("Gtk", "4.0")
        from gi.repository import Gio, Gtk
    except (ImportError, ValueError) as exc:
        raise RuntimeError("GTK4 and python-gobject are required for Settings.") from exc
    return Gio, Gtk


class SettingsApplication:
    def __init__(self):
        self.Gio, self.Gtk = _gtk()
        self.app = self.Gtk.Application(
            application_id="org.archhyprland.Settings",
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
        self.stack = None
        self.app.connect("activate", self.activate)

    def _display(self):
        from gi.repository import Gdk
        display = Gdk.Display.get_default()
        if display is None:
            raise RuntimeError("No active Wayland display is available.")
        return display

    def _label(self, text: str, title: bool = False, css_class: str | None = None):
        label = self.Gtk.Label(label=text, xalign=0, wrap=True)
        label.set_selectable(True)
        if title:
            label.add_css_class("title-2")
        if css_class:
            label.add_css_class(css_class)
        return label

    def _button(self, text: str, callback):
        button = self.Gtk.Button(label=text)
        button.connect("clicked", callback)
        button.set_halign(self.Gtk.Align.START)
        return button

    def _update_status(self, text: str):
        if self.status is not None:
            self.status.set_text(text)

    def _page_shell(self, title: str, description: str):
        Gtk = self.Gtk
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        page.set_margin_top(30)
        page.set_margin_bottom(28)
        page.set_margin_start(34)
        page.set_margin_end(34)
        page.append(self._label(title, True))
        page.append(self._label(description, css_class="settings-subtitle"))
        return page

    def _card(self, title: str, description: str):
        Gtk = self.Gtk
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        card.add_css_class("settings-card")
        card.append(self._label(title, True))
        card.append(self._label(description))
        return card

    def _build_appearance_page(self):
        Gtk = self.Gtk
        page = self._page_shell(
            "Appearance",
            "Choose the desktop color scheme. Supported applications follow the preference through their own toolkit or portal integration.",
        )
        card = self._card(
            "Color scheme",
            "System restores the original desktop preference. Light and Dark request a global color scheme.",
        )
        self.appearance_dropdown = Gtk.DropDown.new_from_strings(["System", "Light", "Dark"])
        current = appearance.get_mode()
        self.appearance_dropdown.set_selected({"system": 0, "light": 1, "dark": 2}[current])
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        row.append(self.appearance_dropdown)
        row.append(self._button("Apply appearance", self.apply_appearance))
        card.append(row)
        page.append(card)
        page.append(self._label(
            "Compatibility varies by application. GTK and portal-aware programs may update live; some Qt, Electron or independently themed applications need a restart or their own setting."
        ))
        return page

    def _build_audio_page(self):
        Gtk = self.Gtk
        page = self._page_shell(
            "Audio",
            "Select the default playback output and microphone/input using the active PipeWire and WirePlumber session.",
        )
        card = self._card(
            "Devices",
            "Device changes are verified with WirePlumber. Audio services are not restarted and existing application streams are not silently moved.",
        )
        output_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        output_row.append(self._label("Playback output"))
        self.output_dropdown = Gtk.DropDown.new_from_strings(["Loading…"])
        self.output_dropdown.set_hexpand(True)
        output_row.append(self.output_dropdown)
        output_row.append(self._button("Set output", self.apply_output))
        card.append(output_row)

        input_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        input_row.append(self._label("Microphone / input"))
        self.input_dropdown = Gtk.DropDown.new_from_strings(["Loading…"])
        self.input_dropdown.set_hexpand(True)
        input_row.append(self.input_dropdown)
        input_row.append(self._button("Set input", self.apply_input))
        card.append(input_row)
        card.append(self._button("Refresh devices", self.refresh_audio))
        page.append(card)
        page.append(self._label(
            "Optional volume indicators, output/microphone mute controls and compact level meters are planned after basic device routing has passed physical acceptance."
        ))
        return page

    def _build_placeholder_page(self, spec):
        page = self._page_shell(spec.title, spec.description)
        card = self._card(spec.state_title, spec.state_description)
        if spec.key == "waybar":
            card.append(self._label(
                "The current branch supplies starter light/dark styles and the live audio module. Theme selection, panel layouts, module visibility/order, icon styles, installed-font selection and font size belong to the next Waybar Studio slice."
            ))
        elif spec.key == "hyprland":
            card.append(self._label(
                "The next Hyprland Studio slice will split defaults, themes, hardware settings and user overrides into validated modules. Applying changes must keep a last-known-good configuration and support rollback."
            ))
        elif spec.key == "notifications":
            card.append(self._label(
                "SwayNC remains the single notification daemon. Its popup and control-center styling will follow the global light/dark preference and later wallpaper accent tokens."
            ))
        elif spec.key == "updates":
            card.append(self._label(
                "The project already has a private update journal and configuration deployment safeguards. A future page will show project, Pacman and Flathub updates separately and require explicit approval before applying changes."
            ))
        card.append(self._label(
            "This page is informational in this release. It does not change desktop configuration yet."
        , css_class="settings-status"))
        page.append(card)
        return page

    def activate(self, _app):
        Gtk = self.Gtk
        self.window = Gtk.ApplicationWindow(application=self.app)
        self.window.set_title("Arch Hyprland Settings")
        self.window.set_default_size(1040, 720)
        self.window.set_size_request(760, 560)

        provider = Gtk.CssProvider()
        provider.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(
            self._display(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        self.css_provider = provider

        root = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        root.add_css_class("settings-shell")

        sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        sidebar.add_css_class("settings-sidebar")
        sidebar.set_size_request(224, -1)
        sidebar.set_margin_top(26)
        sidebar.set_margin_bottom(18)
        sidebar.set_margin_start(12)
        sidebar.set_margin_end(10)

        brand = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        brand.set_margin_start(12)
        brand.set_margin_bottom(8)
        brand.append(self._label("ARCH HYPRLAND", css_class="settings-brand"))
        brand.append(self._label("Desktop settings", css_class="settings-subtitle"))
        sidebar.append(brand)

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(140)
        for spec in navigation.PAGES:
            if spec.key == "appearance":
                child = self._build_appearance_page()
            elif spec.key == "audio":
                child = self._build_audio_page()
            else:
                child = self._build_placeholder_page(spec)
            self.stack.add_titled(child, spec.key, spec.title)
        self.stack.set_visible_child_name("appearance")

        stack_sidebar = Gtk.StackSidebar()
        stack_sidebar.set_stack(self.stack)
        stack_sidebar.set_hexpand(True)
        sidebar.append(stack_sidebar)
        sidebar.append(self._label("M5 · SETTINGS", css_class="settings-status"))

        main = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        main.set_hexpand(True)
        main.set_vexpand(True)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_child(self.stack)
        scroll.set_hexpand(True)
        scroll.set_vexpand(True)
        main.append(scroll)

        footer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        footer.set_margin_start(34)
        footer.set_margin_end(34)
        footer.set_margin_top(10)
        footer.set_margin_bottom(16)
        footer.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        self.status = self._label("", css_class="settings-status")
        footer.append(self.status)
        main.append(footer)

        root.append(sidebar)
        root.append(main)
        self.window.set_child(root)
        self.refresh_audio()
        portal = appearance.get_portal_color_scheme()
        self._update_status(
            f"Appearance: {appearance.get_mode()}. XDG portal color-scheme: {portal if portal is not None else 'not readable'}."
        )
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
        app = SettingsApplication()
        return app.run()
    except RuntimeError as exc:
        print(f"Settings could not start: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
