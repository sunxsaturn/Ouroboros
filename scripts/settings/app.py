#!/usr/bin/env python3
"""GTK4 user-level Settings application for Ouroboros."""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import threading
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import brand_cursor  # noqa: E402
from settings import appearance, audio, hyprland, keybindings, navigation, network, notifications, sddm, updates, waybar  # noqa: E402
from wallpaper import engine as wallpaper_engine  # noqa: E402


CSS = """
window, .settings-shell { background: @theme_bg_color; color: @theme_fg_color; }
.settings-sidebar { background: alpha(@theme_fg_color, 0.035); border-right: 1px solid alpha(@theme_fg_color, 0.12); }
.settings-brand { font-size: 0.82rem; font-weight: 800; letter-spacing: 0.12em; }
.settings-subtitle { color: alpha(@theme_fg_color, 0.68); font-size: 0.88rem; }
.settings-page { padding: 4px 0; }
.settings-page-title { font-size: 1.55rem; font-weight: 780; }
.settings-page .settings-subtitle { font-size: 1.02rem; }
.settings-card { background: alpha(@theme_fg_color, 0.045); border: 1px solid alpha(@theme_fg_color, 0.14); border-radius: 16px; padding: 22px; }
.settings-status { color: alpha(@theme_fg_color, 0.72); font-size: 0.9rem; }
.title-2 { color: @theme_fg_color; font-size: 1.16rem; font-weight: 750; }
button { border-radius: 10px; min-height: 42px; padding: 6px 14px; }
button:focus, row:focus { outline: 2px solid @accent_color; outline-offset: 2px; }
dropdown, combobox { border-radius: 9px; min-height: 40px; min-width: 0; }\n.settings-card label { min-width: 0; }
entry { min-height: 42px; padding: 7px 12px; border-radius: 10px; }
.settings-field-label { font-weight: 650; }
.settings-field { min-width: 0; }
separator { background: alpha(@theme_fg_color, 0.18); }
.dim-label { color: alpha(@theme_fg_color, 0.72); }
stacksidebar row { border-radius: 10px; margin: 4px 6px; padding: 9px 12px; min-height: 40px; font-size: 1.02rem; }
stacksidebar row:selected { background: alpha(@theme_selected_bg_color, 0.28); }
.settings-scroll scrollbar { background: alpha(@theme_fg_color, 0.035); }
.settings-scroll scrollbar.vertical { min-width: 16px; }
.settings-scroll scrollbar.vertical slider { min-width: 12px; min-height: 52px; border-radius: 999px; }
.settings-scroll scrollbar.horizontal { min-height: 16px; }
.settings-scroll scrollbar.horizontal slider { min-height: 12px; min-width: 52px; border-radius: 999px; }
"""


def _safe_appearance_mode() -> tuple[str, str | None]:
    """Read the global mode without making Settings depend on GSettings being available."""
    try:
        mode = appearance.get_mode()
    except (appearance.AppearanceError, OSError, ValueError) as exc:
        return "system", str(exc)
    if mode not in {"system", "light", "dark"}:
        return "system", "The appearance backend returned an unsupported mode."
    return mode, None


def _settings_preview_palette(theme: str) -> tuple[str, str, str, str, str]:
    """Use the active wallpaper for chromatic preview tokens; otherwise stay neutral."""
    if theme == "dark":
        neutral = ("#0c0c0c", "#f2f2f2", "#242424", "#a0a0a0", "#a8a8a8")
    else:
        neutral = ("#f6f6f6", "#121212", "#ececec", "#555555", "#606060")
    try:
        saved = waybar.load_wallpaper_palette()
        if saved is not None:
            tokens = appearance._wallpaper_palette_for_mode(saved, theme)
            return (neutral[0], neutral[1], str(tokens["surface_tint"]),
                    str(tokens["focus"]), str(tokens["secondary"]))
    except (appearance.AppearanceError, waybar.WaybarSettingsError, OSError, ValueError):
        pass
    return neutral


def _report_startup_failure(exc: BaseException, detail: str | None = None) -> None:
    """Print, privately persist and visibly notify about a Settings startup failure."""
    report = (detail or traceback.format_exc())[-32768:]
    print(f"Settings could not start: {exc}", file=sys.stderr)
    print(report, file=sys.stderr)
    try:
        path = appearance._state_file().with_name("settings-startup.log")
        appearance._atomic_write(path, report.encode("utf-8", errors="replace"), 0o600)
    except Exception:
        pass
    notifier = shutil.which("notify-send")
    if notifier:
        try:
            subprocess.run(
                [notifier, "--app-name=Settings", "--urgency=critical",
                 "Settings could not start", str(exc)[:240]],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, timeout=3, check=False, shell=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            pass


def _gtk():
    try:
        import gi
        gi.require_version("Gtk", "4.0")
        from gi.repository import Gio, Gtk
    except (ImportError, ValueError) as exc:
        raise RuntimeError("GTK4 and python-gobject are required for Settings.") from exc
    return Gio, Gtk


class SettingsApplication:
    def __init__(self, initial_page: str = "appearance"):
        self.initial_page = initial_page if initial_page in {page.key for page in navigation.PAGES} else "appearance"
        self.Gio, self.Gtk = _gtk()
        self.app = self.Gtk.Application(
            application_id="org.archhyprland.Settings",
            flags=self.Gio.ApplicationFlags.DEFAULT_FLAGS,
        )
        self.window = None
        self._syncing_controls = False
        self._network_syncing = False
        self.network_busy = False
        self.network_connections = []
        self.network_connection_dropdown = None
        self.network_wifi_switch = None
        self.network_devices_label = None
        self.network_wifi_label = None
        self.network_profile_name_entry = None
        self.network_ipv6_dropdown = None
        self.network_auto_negotiate_switch = None
        self.network_speed_dropdown = None
        self.network_duplex_dropdown = None
        self.network_profile_editor_button = None
        self.network_profile_status = None
        self.network_profile_settings = None
        self.network_profile_initial_name = ""
        self.output_devices = []
        self.input_devices = []
        self.output_dropdown = None
        self.input_dropdown = None
        self.audio_hardware_devices = []
        self.audio_hardware_box = None
        self.appearance_dropdown = None
        self.appearance_load_error = ""
        self.cursor_style_dropdown = None
        self.cursor_style_preview = None
        self.cursor_style_load_error = ""
        self.cursor_style_selected = brand_cursor.DEFAULT_POINTER_STYLE
        self.status = None
        self.css_provider = None
        self.stack = None
        self.waybar_fonts = list(waybar.available_fonts())
        self.waybar_nerd_font = waybar.available_nerd_font()
        self.waybar_controls = {}
        self.waybar_module_sequence = list(waybar.default_preferences()["module_sequence"])
        self.waybar_sequence_status = None
        self.waybar_preview = None
        self.waybar_preview_css = None
        self.waybar_load_error = ""
        self.hyprland_controls = {}
        self.hyprland_monitor_inventory = []
        self.hyprland_monitor_dropdown = None
        self.hyprland_monitor_mode_dropdown = None
        self.hyprland_monitor_scale = None
        self.hyprland_monitor_scale_values = []
        self.hyprland_monitor_position = None
        self.hyprland_monitor_status = None
        self.hyprland_monitor_refresh_button = None
        self.hyprland_restore_button = None
        self.hyprland_busy = False
        self.hyprland_monitor_refresh_busy = False
        self.hyprland_input_controls = {}
        self.hyprland_input_status = None
        self.hyprland_preview = None
        self.hyprland_preview_css = None
        self.hyprland_load_error = ""
        self.notification_controls = {}
        self.notification_preview = None
        self.notification_preview_css = None
        self.notification_load_error = ""
        self.updates_button = None
        self.updates_download_button = None
        self.updates_auto_switch = None
        self.updates_download_status = None
        self.updates_busy = False
        self.updates_download_busy = False
        self.updates_results = {}
        try:
            self.updates_auto_download = updates.get_auto_download_enabled()
            self.updates_auto_download_error = ""
        except updates.UpdateCheckError as exc:
            self.updates_auto_download = False
            self.updates_auto_download_error = str(exc)
        self.sddm_themes = []
        self.sddm_fonts = []
        self.sddm_cursors = []
        self.sddm_theme_dropdown = None
        self.sddm_font_dropdown = None
        self.sddm_cursor_dropdown = None
        self.sddm_cursor_size = None
        self.sddm_background_entry = None
        self.sddm_background_button = None
        self.sddm_background_hint = None
        self.sddm_status = None
        self.sddm_restore_button = None
        self.sddm_action_controls = []
        self.sddm_busy = False
        self.sddm_apply_source_id = 0
        self.updates_checked_label = None
        try:
            self.notification_preferences = notifications.load_preferences()
        except notifications.NotificationSettingsError as exc:
            self.notification_preferences = notifications.default_preferences()
            self.notification_load_error = str(exc)
        try:
            if self.waybar_fonts:
                self.waybar_preferences = waybar.load_preferences(
                    fonts=self.waybar_fonts,
                    nerd_font=self.waybar_nerd_font,
                )
            else:
                self.waybar_preferences = waybar.default_preferences()
                self.waybar_load_error = "Fontconfig did not report a supported installed font; applying Waybar settings is disabled."
        except waybar.WaybarSettingsError as exc:
            self.waybar_preferences = waybar.default_preferences()
            self.waybar_load_error = str(exc)
        try:
            self.hyprland_preferences = hyprland.load_preferences()
        except hyprland.HyprlandSettingsError as exc:
            self.hyprland_preferences = hyprland.default_preferences()
            self.hyprland_load_error = str(exc)
        self.app.connect("activate", self._activate_safely)

    def _display(self):
        from gi.repository import Gdk
        display = Gdk.Display.get_default()
        if display is None:
            raise RuntimeError("No active Wayland display is available.")
        return display

    def _label(self, text: str, title: bool = False, css_class: str | None = None):
        # Allow long hardware names, paths and profile labels to wrap even inside
        # narrow horizontal containers instead of forcing sibling widgets to overlap.
        from gi.repository import Pango

        label = self.Gtk.Label(label=text, xalign=0, wrap=True)
        label.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        label.set_hexpand(True)
        label.set_halign(self.Gtk.Align.FILL)
        label.set_selectable(True)
        if title:
            label.add_css_class("title-2")
        if css_class:
            label.add_css_class(css_class)
        return label

    def _setting_field(self, text: str, control):
        """Build a vertically stacked form field that remains readable in narrow panels."""
        Gtk = self.Gtk
        field = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        field.set_hexpand(True)
        field.append(self._label(text))
        control.set_hexpand(True)
        control.set_halign(Gtk.Align.FILL)
        field.append(control)
        return field

    def _button(self, text: str, callback):
        button = self.Gtk.Button(label=text)
        button.connect("clicked", callback)
        button.set_halign(self.Gtk.Align.START)
        return button

    def _connect_live_control(self, control, signal: str, callback):
        """Apply a setting as soon as the user changes its control."""
        def changed(*_args):
            if not self._syncing_controls:
                callback()
        control.connect(signal, changed)

    def _update_status(self, text: str):
        if self.status is not None:
            self.status.set_text(text)

    def _page_shell(self, title: str, description: str):
        Gtk = self.Gtk
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=22)
        page.add_css_class("settings-page")
        page.set_hexpand(True)
        page.set_margin_top(34)
        page.set_margin_bottom(32)
        page.set_margin_start(42)
        page.set_margin_end(42)
        page.append(self._label(title, True, "settings-page-title"))
        page.append(self._label(description, css_class="settings-subtitle"))
        return page

    def _card(self, title: str, description: str):
        Gtk = self.Gtk
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        card.set_hexpand(True)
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
        current, error = _safe_appearance_mode()
        if error:
            self.appearance_load_error = error
        self.appearance_dropdown.set_selected({"system": 0, "light": 1, "dark": 2}[current])
        card.append(self.appearance_dropdown)
        self._connect_live_control(self.appearance_dropdown, "notify::selected", self.apply_appearance)
        page.append(card)

        cursor_card = self._card(
            "Mouse pointer",
            "Choose the pointer artwork used for both idle and clickable states. Dragon talon, royal broadsword, crowned scepter, scribe's quill and arcane grimoire are available.",
        )
        self.cursor_style_dropdown = Gtk.DropDown.new_from_strings(
            [brand_cursor.POINTER_STYLE_OPTIONS[key] for key in brand_cursor.POINTER_STYLE_OPTIONS]
        )
        try:
            self.cursor_style_selected = brand_cursor.load_pointer_style()
        except brand_cursor.CursorPaletteError as exc:
            self.cursor_style_load_error = str(exc)
            self.cursor_style_selected = brand_cursor.DEFAULT_POINTER_STYLE
        pointer_styles = tuple(brand_cursor.POINTER_STYLE_OPTIONS)
        self.cursor_style_dropdown.set_selected(pointer_styles.index(self.cursor_style_selected))
        self.cursor_style_dropdown.set_sensitive(not bool(self.cursor_style_load_error))

        pointer_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=18)
        pointer_row.set_hexpand(True)
        pointer_row.append(self._setting_field("Pointer design", self.cursor_style_dropdown))
        self.cursor_style_preview = Gtk.Picture()
        self.cursor_style_preview.set_size_request(112, 112)
        self.cursor_style_preview.set_can_shrink(True)
        pointer_row.append(self.cursor_style_preview)
        cursor_card.append(pointer_row)
        self._update_cursor_style_preview(self.cursor_style_selected)
        self._connect_live_control(
            self.cursor_style_dropdown, "notify::selected", self.apply_cursor_style
        )
        page.append(cursor_card)
        if self.cursor_style_load_error:
            page.append(self._label(
                f"Saved cursor preference could not be loaded: {self.cursor_style_load_error}",
                css_class="settings-status",
            ))
        else:
            page.append(self._label(
                "Idle and clickable pointers use the exact same selected artwork. Drag, text, wait and resize roles retain their dedicated symbols. The selected design is rendered at 30 px and 60 px, and its accent follows the wallpaper."
            ))

        page.append(self._label(
            "Compatibility varies by application. GTK and portal-aware programs may update live; some Qt, Electron or independently themed applications need a restart or their own setting."
        ))
        if self.appearance_load_error:
            page.append(self._label(
                f"System appearance could not be read; Settings is using the System fallback. Details: {self.appearance_load_error}",
                css_class="settings-status",
            ))
        return page

    def _build_network_page(self):
        Gtk = self.Gtk
        page = self._page_shell(
            "Network",
            "NetworkManager device, saved-profile and connection settings. Passwords and secrets remain inside NetworkManager.",
        )
        wifi_card = self._card(
            "Wi-Fi",
            "Toggle the wireless radio and inspect nearby access points.",
        )
        wifi_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.network_wifi_switch = Gtk.Switch()
        self.network_wifi_switch.set_valign(Gtk.Align.CENTER)
        wifi_row.append(self._label("Wi-Fi radio"))
        wifi_row.append(self.network_wifi_switch)
        wifi_card.append(wifi_row)
        self.network_wifi_radio_label = self._label("Wi-Fi status has not been checked.")
        wifi_card.append(self.network_wifi_radio_label)
        page.append(wifi_card)

        connections_card = self._card(
            "Connections",
            "Choose a saved Wi-Fi, Ethernet, VPN or other NetworkManager profile. You can connect, disconnect, refresh, or edit every property.",
        )
        self.network_connection_dropdown = Gtk.DropDown.new_from_strings(["No saved connections"])
        self.network_connection_dropdown.set_hexpand(True)
        connections_card.append(self._setting_field("Saved profile", self.network_connection_dropdown))
        connection_actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        connection_actions.append(self._button("Connect", self.connect_network_profile))
        connection_actions.append(self._button("Disconnect", self.disconnect_network_profile))
        connection_actions.append(self._button("Refresh", self.refresh_network))
        self.network_profile_editor_button = self._button("All NetworkManager options…", self.open_network_profile_editor)
        connection_actions.append(self.network_profile_editor_button)
        connections_card.append(connection_actions)
        page.append(connections_card)

        profile_card = self._card(
            "Profile properties",
            "Edit common NetworkManager properties here. For every advanced property, including routes, DNS, 802.1X, VLAN, proxy, VPN and device-specific settings, use the full NetworkManager editor.",
        )
        self.network_profile_name_entry = Gtk.Entry()
        self.network_profile_name_entry.set_placeholder_text("Connection name or Wi-Fi network name")
        profile_card.append(self._setting_field("Network name / SSID", self.network_profile_name_entry))
        self.network_ipv6_dropdown = Gtk.DropDown.new_from_strings([
            "Automatic", "DHCP", "Link-local", "Manual", "Shared", "Disabled", "Ignore"
        ])
        profile_card.append(self._setting_field("IPv6 method", self.network_ipv6_dropdown))
        negotiation_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.network_auto_negotiate_switch = Gtk.Switch()
        negotiation_row.append(self._label("Ethernet speed negotiation"))
        negotiation_row.append(self.network_auto_negotiate_switch)
        profile_card.append(negotiation_row)
        speed_grid = Gtk.Grid(column_spacing=14, row_spacing=8)
        self.network_speed_dropdown = Gtk.DropDown.new_from_strings([
            "Choose speed", "10 Mbps", "100 Mbps", "1 Gbps", "2.5 Gbps",
            "5 Gbps", "10 Gbps", "20 Gbps", "25 Gbps", "40 Gbps", "50 Gbps", "100 Gbps"
        ])
        self.network_duplex_dropdown = Gtk.DropDown.new_from_strings(["Choose duplex", "Half", "Full"])
        speed_grid.attach(self._setting_field("Manual link speed", self.network_speed_dropdown), 0, 0, 1, 1)
        speed_grid.attach(self._setting_field("Duplex mode", self.network_duplex_dropdown), 1, 0, 1, 1)
        profile_card.append(speed_grid)
        self.network_profile_status = self._label("Choose a saved connection to edit its properties.", css_class="settings-status")
        profile_card.append(self.network_profile_status)
        page.append(profile_card)

        devices_card = self._card(
            "Network devices",
            "Live device state reported by NetworkManager, including Ethernet, Wi-Fi, Bluetooth PAN and VPN devices.",
        )
        self.network_devices_label = self._label("No device information yet.")
        devices_card.append(self.network_devices_label)
        page.append(devices_card)

        access_points_card = self._card(
            "Available Wi-Fi networks",
            "Nearby access points are listed for discovery. Create or edit secured profiles using NetworkManager so credentials are handled by its secret agent.",
        )
        self.network_wifi_label = self._label("No scan has been performed.")
        access_points_card.append(self.network_wifi_label)
        page.append(access_points_card)

        self.network_wifi_switch.connect("notify::active", self._on_network_wifi_toggled)
        self.network_connection_dropdown.connect("notify::selected", self._on_network_connection_selected)
        self.network_profile_name_entry.connect("activate", self.apply_network_profile_settings)
        self.network_ipv6_dropdown.connect("notify::selected", self.apply_network_profile_settings)
        self.network_auto_negotiate_switch.connect("notify::active", self._on_network_auto_negotiate_toggled)
        self.network_speed_dropdown.connect("notify::selected", self.apply_network_profile_settings)
        self.network_duplex_dropdown.connect("notify::selected", self.apply_network_profile_settings)
        return page

    def refresh_network(self, *_args):
        if self.network_busy:
            return
        self.network_busy = True
        self._update_status("Refreshing NetworkManager devices and nearby Wi-Fi networks…")
        import threading
        from gi.repository import GLib

        def worker():
            try:
                overview = network.overview()
                error = ""
            except Exception as exc:
                overview = None
                error = f"{type(exc).__name__}: {exc}"
            GLib.idle_add(self._render_network_overview, overview, error)

        threading.Thread(
            target=worker,
            name="settings-network-refresh",
            daemon=True,
        ).start()

    def _render_network_overview(self, overview, error=""):
        self.network_busy = False
        if error or overview is None:
            self._update_status(f"NetworkManager status unavailable: {error or 'unknown error'}")
            if self.network_wifi_radio_label is not None:
                self.network_wifi_radio_label.set_text(f"Status unavailable: {error or 'unknown error'}")
            if self.network_devices_label is not None:
                self.network_devices_label.set_text("Device information unavailable.")
            if self.network_wifi_label is not None:
                self.network_wifi_label.set_text("Wi-Fi scan unavailable.")
            return False
        self._network_syncing = True
        try:
            if self.network_wifi_switch is not None:
                self.network_wifi_switch.set_active(bool(overview["wifi_enabled"]))
            self.network_connections = list(overview["connections"])
            if self.network_connection_dropdown is not None:
                labels = [
                    f"{item['name']} · {item['type']}"
                    + (f" · {item['device']}" if item["device"] and item["device"] != "--" else "")
                    for item in self.network_connections
                ]
                selected = next(
                    (index for index, item in enumerate(self.network_connections)
                     if item["device"] and item["device"] != "--"),
                    0,
                )
                self.network_connection_dropdown.set_model(
                    self.Gtk.StringList.new(labels if labels else ["No saved connections"])
                )
                self.network_connection_dropdown.set_selected(selected)
            if self.network_devices_label is not None:
                devices = overview["devices"]
                self.network_devices_label.set_text(
                    "\n".join(
                        f"{item['device']} — {item['type']} — {item['state']}"
                        + (f" — {item['connection']}" if item["connection"] and item["connection"] != "--" else "")
                        for item in devices
                    ) or "No network devices were reported."
                )
            if self.network_wifi_label is not None:
                networks = overview["wifi_networks"]
                lines = [
                    f"{'* ' if item['in_use'] == '*' else ''}{item['ssid']} — {item['signal']}% — {item['security'] or 'Open'}"
                    for item in networks[:30]
                ]
                if overview["wifi_error"]:
                    lines.append(f"Scan notice: {overview['wifi_error']}")
                self.network_wifi_label.set_text("\n".join(lines) if lines else (
                    "No access points found." if overview["wifi_enabled"] else "Wi-Fi is disabled."
                ))
            if self.network_wifi_radio_label is not None:
                self.network_wifi_radio_label.set_text(
                    "Wi-Fi radio is enabled." if overview["wifi_enabled"] else "Wi-Fi radio is disabled."
                )
            self._update_status(
                f"NetworkManager: {overview['state']}. Wi-Fi "
                f"{'enabled' if overview['wifi_enabled'] else 'disabled'}. "
                f"{len(self.network_connections)} saved profiles."
            )
        finally:
            self._network_syncing = False
        self._on_network_connection_selected()
        return False

    def _run_network_action(self, operation, description):
        if self.network_busy:
            self._update_status("A NetworkManager operation is already running.")
            return
        self.network_busy = True
        self._update_status(description)
        import threading
        from gi.repository import GLib

        def worker():
            try:
                message = operation()
                error = ""
            except Exception as exc:
                message = ""
                error = f"{type(exc).__name__}: {exc}"
            GLib.idle_add(self._finish_network_action, message, error)

        threading.Thread(
            target=worker,
            name="settings-network-action",
            daemon=True,
        ).start()

    def _on_network_connection_selected(self, *_args):
        if self._network_syncing:
            return
        item = self._selected_network_connection()
        if item is None:
            self.network_profile_settings = None
            if self.network_profile_status is not None:
                self.network_profile_status.set_text("Choose a saved connection to edit its properties.")
            if self.network_profile_editor_button is not None:
                self.network_profile_editor_button.set_sensitive(False)
            return
        import threading
        from gi.repository import GLib

        uuid = item["uuid"]
        def worker():
            try:
                properties = network.connection_properties(uuid)
                error = ""
            except Exception as exc:
                properties = None
                error = f"{type(exc).__name__}: {exc}"
            GLib.idle_add(self._render_network_profile, uuid, properties, error)

        threading.Thread(
            target=worker,
            name="settings-network-profile",
            daemon=True,
        ).start()

    def _render_network_profile(self, uuid, properties, error=""):
        item = self._selected_network_connection()
        if item is None or item["uuid"] != uuid:
            return False
        if error or properties is None:
            self.network_profile_settings = None
            self.network_profile_status.set_text(f"Could not read profile properties: {error or 'unknown error'}")
            self.network_profile_editor_button.set_sensitive(True)
            return False
        self._network_syncing = True
        try:
            self.network_profile_settings = dict(properties)
            wireless = properties["type"] == "802-11-wireless"
            displayed_name = properties["ssid"] if wireless and properties["ssid"] else properties["name"]
            self.network_profile_initial_name = displayed_name
            self.network_profile_name_entry.set_text(displayed_name)
            ipv6 = properties.get("ipv6_method", "auto")
            if ipv6 not in network.IPV6_METHODS:
                ipv6 = "auto"
            self.network_ipv6_dropdown.set_selected(network.IPV6_METHODS.index(ipv6))
            ethernet = properties["type"] == "802-3-ethernet"
            auto = properties.get("auto_negotiate", "") in {"yes", "true", "1"}
            self.network_auto_negotiate_switch.set_active(auto)
            self.network_auto_negotiate_switch.set_sensitive(ethernet)
            speed_values = (10, 100, 1000, 2500, 5000, 10000, 20000, 25000, 40000, 50000, 100000)
            try:
                speed = int(properties.get("speed", ""))
            except (TypeError, ValueError):
                speed = -1
            speed_index = speed_values.index(speed) + 1 if speed in speed_values else 0
            self.network_speed_dropdown.set_selected(speed_index)
            duplex = properties.get("duplex", "").casefold()
            self.network_duplex_dropdown.set_selected({"half": 1, "full": 2}.get(duplex, 0))
            self.network_speed_dropdown.set_sensitive(ethernet and not auto)
            self.network_duplex_dropdown.set_sensitive(ethernet and not auto)
            self.network_profile_status.set_text(
                f"{properties['type']} · IPv6 {ipv6}"
                + (f" · {'automatic' if auto else 'manual'} Ethernet negotiation" if ethernet else "")
                + " · Advanced properties are available in NetworkManager's full editor."
            )
            self.network_profile_editor_button.set_sensitive(True)
        finally:
            self._network_syncing = False
        return False

    def _on_network_auto_negotiate_toggled(self, *_args):
        if self._network_syncing:
            return
        ethernet = bool(
            self.network_profile_settings
            and self.network_profile_settings.get("type") == "802-3-ethernet"
        )
        manual = ethernet and not self.network_auto_negotiate_switch.get_active()
        self.network_speed_dropdown.set_sensitive(manual)
        self.network_duplex_dropdown.set_sensitive(manual)
        current_auto = bool(
            self.network_profile_settings
            and self.network_profile_settings.get("auto_negotiate", "") in {"yes", "true", "1"}
        )
        # Switching from automatic to manual requires the user to choose a
        # speed and duplex pair first. Do not persist a partial profile.
        if manual and current_auto:
            self.network_profile_status.set_text(
                "Choose a manual link speed and duplex. The profile changes after both are selected."
            )
            return
        self.apply_network_profile_settings()

    def apply_network_profile_settings(self, *_args):
        if self._network_syncing or self.network_busy or not self.network_profile_settings:
            return
        item = self._selected_network_connection()
        if item is None:
            return
        current = self.network_profile_settings
        name_text = self.network_profile_name_entry.get_text().strip()
        name = name_text if name_text != self.network_profile_initial_name else None
        ipv6_index = self.network_ipv6_dropdown.get_selected()
        ipv6 = network.IPV6_METHODS[ipv6_index] if 0 <= ipv6_index < len(network.IPV6_METHODS) else None
        if ipv6 == current.get("ipv6_method", "auto"):
            ipv6 = None
        ethernet = current.get("type") == "802-3-ethernet"
        current_auto = current.get("auto_negotiate", "") in {"yes", "true", "1"}
        requested_auto = self.network_auto_negotiate_switch.get_active() if ethernet else None
        auto = requested_auto if ethernet and requested_auto != current_auto else None
        speed = None
        duplex = None
        if ethernet and not self.network_auto_negotiate_switch.get_active():
            speed_values = (10, 100, 1000, 2500, 5000, 10000, 20000, 25000, 40000, 50000, 100000)
            speed_index = self.network_speed_dropdown.get_selected()
            duplex_index = self.network_duplex_dropdown.get_selected()
            if speed_index <= 0 or not 0 <= speed_index - 1 < len(speed_values) or duplex_index not in {1, 2}:
                self.network_profile_status.set_text("Select a manual Ethernet speed and duplex before disabling auto-negotiation.")
                return
            # NetworkManager expects speed and duplex as a pair whenever
            # auto-negotiation is disabled, even when only IPv6 or the profile
            # name is being changed on an already-manual Ethernet connection.
            speed = speed_values[speed_index - 1]
            duplex = ("", "half", "full")[duplex_index]
        if name is None and ipv6 is None and auto is None and speed is None and duplex is None:
            return
        def operation():
            updated = network.update_connection(
                item["uuid"], name=name, ipv6_method=ipv6,
                auto_negotiate=auto, speed=speed, duplex=duplex,
            )
            return f"Saved {updated['name']} profile settings."
        self._run_network_action(operation, f"Saving NetworkManager profile {item['name']}…")

    def open_network_profile_editor(self, *_args):
        item = self._selected_network_connection()
        if item is None:
            self._update_status("Choose a saved connection first.")
            return
        try:
            message = network.open_connection_editor(item["uuid"])
            self._update_status(message)
        except (network.NetworkControlError, OSError, ValueError) as exc:
            self._update_status(f"Could not open the full NetworkManager editor: {exc}")

    def _finish_network_action(self, message, error):
        self.network_busy = False
        self._update_status(error or message)
        self.refresh_network()
        return False

    def _on_network_wifi_toggled(self, switch, *_args):
        if self._network_syncing:
            return
        enabled = switch.get_active()
        self._run_network_action(
            lambda: network.set_wifi_enabled(enabled),
            "Changing the Wi-Fi radio…",
        )


    def _selected_network_connection(self):
        if self.network_connection_dropdown is None:
            return None
        selected = self.network_connection_dropdown.get_selected()
        if selected < 0 or selected >= len(self.network_connections):
            return None
        return self.network_connections[selected]

    def connect_network_profile(self, *_args):
        item = self._selected_network_connection()
        if item is None:
            self._update_status("Choose an existing saved connection first.")
            return
        def operation():
            network.activate_connection(item["uuid"])
            return f"Connected using saved profile: {item['name']}."
        self._run_network_action(
            operation,
            f"Connecting with saved profile {item['name']}…",
        )

    def disconnect_network_profile(self, *_args):
        item = self._selected_network_connection()
        if item is None:
            self._update_status("Choose an existing saved connection first.")
            return
        def operation():
            network.deactivate_connection(item["uuid"])
            return f"Disconnected saved profile: {item['name']}."
        self._run_network_action(
            operation,
            f"Disconnecting saved profile {item['name']}…",
        )

    def _build_audio_page(self):
        Gtk = self.Gtk
        page = self._page_shell(
            "Audio",
            "Choose the default playback and microphone endpoints using the same names shown in QPWGraph. Enable or disable physical audio devices by selecting their WirePlumber profiles.",
        )

        output_card = self._card(
            "Playback output",
            "Choose the default output for new playback streams. Existing application streams are not moved.",
        )
        output_controls = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.output_dropdown = Gtk.DropDown.new_from_strings(["Loading…"])
        self.output_dropdown.set_hexpand(True)
        output_controls.append(self.output_dropdown)
        output_card.append(output_controls)
        page.append(output_card)

        input_card = self._card(
            "Microphone and input",
            "Choose the default input for new capture streams. Existing application streams are not moved.",
        )
        input_controls = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.input_dropdown = Gtk.DropDown.new_from_strings(["Loading…"])
        self.input_dropdown.set_hexpand(True)
        input_controls.append(self.input_dropdown)
        input_card.append(input_controls)
        page.append(input_card)

        hardware_card = self._card(
            "Audio hardware",
            "Switch a device Off to disable all of its endpoints. Switch it on to restore its last active profile. Changing a profile can interrupt streams that use that device.",
        )
        self.audio_hardware_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=10,
        )
        self.audio_hardware_box.set_hexpand(True)
        hardware_card.append(self.audio_hardware_box)
        page.append(hardware_card)

        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        actions.append(self._button("Refresh devices", self.refresh_audio))
        page.append(actions)
        page.append(self._label(
            "Device names come from PipeWire's human-readable node descriptions and match QPWGraph. Profile changes are applied through WirePlumber; device names are not overwritten.",
            css_class="settings-status",
        ))
        return page

    def _build_waybar_page(self):
        Gtk = self.Gtk
        page = self._page_shell(
            "Waybar Studio",
            "Changes are saved and applied to the running panel immediately. The preview follows your controls, and failed updates restore the last-known-good configuration.",
        )
        layout = self._card(
            "Panel layout",
            "Choose where the panel sits, its thickness and the space between modules.",
        )
        grid = Gtk.Grid(column_spacing=16, row_spacing=10)
        grid.set_hexpand(True)
        specs = (
            ("Theme", "theme", ("Follow system", "Light", "Dark")),
            ("Position", "position", ("Top", "Bottom", "Left", "Right")),
            ("Surface style", "surface_style", ("Capsule", "Minimal", "Flat", "Translucent", "Islands", "Outline", "Compact")),
        )
        for field_index, (label, key, values) in enumerate(specs):
            control = Gtk.DropDown.new_from_strings(list(values))
            self.waybar_controls[key] = control
            grid.attach(
                self._setting_field(label, control),
                field_index % 2, field_index // 2, 1, 1,
            )
        self.waybar_controls["thickness"] = Gtk.SpinButton.new_with_range(24, 80, 1)
        self.waybar_controls["spacing"] = Gtk.SpinButton.new_with_range(0, 32, 1)
        self.waybar_controls["module_padding"] = Gtk.SpinButton.new_with_range(0, 24, 1)
        self.waybar_controls["corner_radius"] = Gtk.SpinButton.new_with_range(0, 24, 1)
        numeric_specs = (
            ("Thickness", "thickness"),
            ("Module spacing", "spacing"),
            ("Module padding", "module_padding"),
            ("Corner radius", "corner_radius"),
        )
        for field_index, (label, key) in enumerate(numeric_specs, start=len(specs)):
            grid.attach(
                self._setting_field(label, self.waybar_controls[key]),
                field_index % 2, field_index // 2, 1, 1,
            )
        layout.append(grid)
        page.append(layout)

        typography = self._card(
            "Typography and icons",
            "Only a short list of fonts reported as installed by fontconfig is offered. Nerd Font glyphs are available only when a Symbols Nerd Font is installed.",
        )
        font_grid = Gtk.Grid(column_spacing=16, row_spacing=10)
        font_grid.set_hexpand(True)
        self.waybar_controls["font_family"] = Gtk.DropDown.new_from_strings(
            self.waybar_fonts if self.waybar_fonts else ["No supported installed font"]
        )
        self.waybar_controls["font_family"].set_sensitive(bool(self.waybar_fonts))
        self.waybar_controls["font_size"] = Gtk.SpinButton.new_with_range(9, 24, 1)
        icon_options = ["Text", "Nerd Font"] if self.waybar_nerd_font else ["Text"]
        self.waybar_controls["icon_style"] = Gtk.DropDown.new_from_strings(icon_options)
        for field_index, (label, key) in enumerate((
            ("Installed font", "font_family"),
            ("Font size", "font_size"),
            ("Icon style", "icon_style"),
        )):
            font_grid.attach(
                self._setting_field(label, self.waybar_controls[key]),
                field_index % 2, field_index // 2, 1, 1,
            )
        typography.append(font_grid)
        page.append(typography)

        presets_card = self._card(
            "Layout presets",
            "Choose a curated starting point. Presets change panel geometry, module placement and grouping while preserving theme, typography, clock and icon choices.",
        )
        self.waybar_preset_selector = Gtk.DropDown.new_from_strings([
            "Balanced", "Compact", "Metrics focused", "Minimal"
        ])
        self.waybar_preset_selector.set_hexpand(True)
        preset_controls = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        preset_controls.append(self.waybar_preset_selector)
        presets_card.append(preset_controls)
        page.append(presets_card)

        modules = self._card(
            "Module layout",
            "Choose which launcher, workspace, window, media, system, connectivity, audio and notification modules appear in each panel group. Hide any optional module and reorder items inside each group.",
        )
        module_grid = Gtk.Grid(column_spacing=16, row_spacing=10)
        module_grid.set_hexpand(True)
        self.waybar_module_labels = {
            "launcher": "App launcher",
            "workspaces": "Workspaces",
            "window": "Active window title",
            "clock": "Clock",
            "media": "Media player",
            "cpu": "CPU usage",
            "memory": "Memory usage",
            "temperature": "System temperature",
            "disk": "Root disk usage",
            "network": "Network / transfer speed",
            "bluetooth": "Bluetooth",
            "audio": "Audio devices",
            "notifications": "Notifications / DND",
            "language": "Keyboard layout",
            "idle": "Idle inhibitor",
            "updates": "Software updates",
            "tray": "System tray",
        }
        module_options = {
            key: (("Left", "Center", "Right", "Hidden") if key in waybar.OPTIONAL_MODULES
                  else ("Left", "Center", "Right"))
            for key in waybar.MODULE_KEYS
        }
        for field_index, key in enumerate(waybar.MODULE_KEYS):
            control = Gtk.DropDown.new_from_strings(list(module_options[key]))
            self.waybar_controls[f"module_{key}"] = control
            module_grid.attach(
                self._setting_field(self.waybar_module_labels[key], control),
                field_index % 2, field_index // 2, 1, 1,
            )
        self.waybar_controls["module_order"] = Gtk.DropDown.new_from_strings([
            "Project order", "Audio first", "Metrics first", "Tray first", "Custom order"
        ])
        self.waybar_controls["module_order"].connect(
            "notify::selected", self.waybar_module_order_changed
        )
        order_row = self._setting_field(
            "Order within each group", self.waybar_controls["module_order"]
        )
        module_rows = (len(waybar.MODULE_KEYS) + 1) // 2
        module_grid.attach(order_row, 0, module_rows, 2, 1)
        modules.append(module_grid)
        page.append(modules)

        custom_order = self._card(
            "Custom module order",
            "Move a module earlier or later within its current left, center or right group. These keyboard-accessible controls never move modules between groups.",
        )
        order_editor = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.waybar_controls["sequence_module"] = Gtk.DropDown.new_from_strings([
            self.waybar_module_labels[key] for key in waybar.MODULE_KEYS
        ])
        self.waybar_controls["sequence_module"].set_hexpand(True)
        order_editor.append(self.waybar_controls["sequence_module"])
        order_actions = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        order_actions.append(self._button(
            "Move earlier", lambda *_args: self.move_waybar_module(-1)
        ))
        order_actions.append(self._button(
            "Move later", lambda *_args: self.move_waybar_module(1)
        ))
        order_editor.append(order_actions)
        custom_order.append(order_editor)
        self.waybar_sequence_status = self._label(
            "Choose a module and move it within its group. Each change is saved and reflected on the panel immediately.",
            css_class="settings-status",
        )
        custom_order.append(self.waybar_sequence_status)
        page.append(custom_order)

        clock_card = self._card(
            "Clock format",
            "Choose a predefined 12-hour or 24-hour display. Arbitrary format strings are not accepted.",
        )
        self.waybar_controls["clock_format"] = Gtk.DropDown.new_from_strings([
            "24-hour · Tue 01 Dec  18:30",
            "12-hour · Tue 01 Dec  06:30 PM",
            "Compact · 18:30",
            "Long · Tuesday, 01 December 2026  18:30",
        ])
        self.waybar_controls["clock_format"].set_hexpand(True)
        clock_card.append(self.waybar_controls["clock_format"])
        page.append(clock_card)

        preview = self._card(
            "Preview",
            "This preview follows the live panel configuration. Changes are also applied to Waybar immediately.",
        )
        self.waybar_preview = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.waybar_preview.add_css_class("waybar-preview")
        self.waybar_preview.set_hexpand(True)
        preview.append(self.waybar_preview)
        page.append(preview)

        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        restore_button = self._button("Restore defaults", self.restore_waybar_defaults)
        restore_button.set_sensitive(bool(self.waybar_fonts))
        actions.append(restore_button)
        page.append(actions)
        page.append(self._label(
            "Each change preserves dated backups, validates the managed configuration and asks a running Waybar to reload. Failed writes or reloads restore the previous files; PipeWire is never restarted and active streams are not moved.",
            css_class="settings-status",
        ))
        if self.waybar_load_error:
            page.append(self._label(f"Saved preferences could not be loaded: {self.waybar_load_error}", css_class="settings-status"))
        self._set_waybar_controls(self.waybar_preferences)
        for key, control in self.waybar_controls.items():
            if key in {"sequence_module", "surface_style"}:
                continue
            signal = "value-changed" if key in {"thickness", "spacing", "module_padding", "corner_radius", "font_size"} else "notify::selected"
            self._connect_live_control(control, signal, self._on_waybar_control_changed)
        self._connect_live_control(
            self.waybar_controls["surface_style"],
            "notify::selected",
            self.apply_waybar_surface_style,
        )
        self._connect_live_control(self.waybar_preset_selector, "notify::selected", self.apply_waybar_layout_preset)
        self.preview_waybar()
        return page

    def _set_waybar_controls(self, preferences):
        was_syncing = self._syncing_controls
        self._syncing_controls = True
        try:
            controls = self.waybar_controls
            selections = {
                "theme": {"system": 0, "light": 1, "dark": 2},
                "position": {"top": 0, "bottom": 1, "left": 2, "right": 3},
                "icon_style": {"text": 0, "nerd": 1},
                "surface_style": {name: index for index, name in enumerate(waybar.SURFACE_STYLES)},
                "clock_format": {"standard_24": 0, "standard_12": 1, "compact_24": 2, "long_24": 3},
            }
            for key, mapping in selections.items():
                if key in controls:
                    controls[key].set_selected(mapping.get(str(preferences[key]), 0))
            order_choices = ("project", "audio_first", "metrics_first", "tray_first", "custom")
            self.waybar_module_sequence = list(preferences["module_sequence"])
            if "module_order" in controls:
                controls["module_order"].set_selected(order_choices.index(preferences["module_order"]))
            for key in waybar.MODULE_KEYS:
                choices = (*waybar.MODULE_ZONES, "hidden") if key in waybar.OPTIONAL_MODULES else waybar.MODULE_ZONES
                controls[f"module_{key}"].set_selected(
                    choices.index(preferences["module_positions"][key])
                )
            if "font_family" in controls and self.waybar_fonts:
                controls["font_family"].set_selected(
                    self.waybar_fonts.index(preferences["font_family"])
                    if preferences["font_family"] in self.waybar_fonts else 0
                )
            for key in ("thickness", "spacing", "font_size", "module_padding", "corner_radius"):
                if key in controls:
                    controls[key].set_value(float(preferences[key]))
        finally:
            self._syncing_controls = was_syncing

    def _on_waybar_control_changed(self, *_args):
        self.preview_waybar()
        self.apply_waybar()

    def _read_waybar_controls(self):
        controls = self.waybar_controls
        selected = {
            "theme": ("system", "light", "dark"),
            "position": ("top", "bottom", "left", "right"),
            "icon_style": ("text", "nerd") if self.waybar_nerd_font else ("text",),
            "surface_style": waybar.SURFACE_STYLES,
            "clock_format": ("standard_24", "standard_12", "compact_24", "long_24"),
        }
        values = {}
        for key, choices in selected.items():
            index = controls[key].get_selected()
            if index >= len(choices):
                raise waybar.WaybarSettingsError(f"Choose a valid {key.replace('_', ' ')}.")
            values[key] = choices[index]
        font_index = controls["font_family"].get_selected()
        if not self.waybar_fonts or font_index >= len(self.waybar_fonts):
            raise waybar.WaybarSettingsError("No supported installed font is available.")
        values["font_family"] = self.waybar_fonts[font_index]
        for key in ("thickness", "spacing", "font_size", "module_padding", "corner_radius"):
            values[key] = controls[key].get_value_as_int()
        choices = {
            key: ((*waybar.MODULE_ZONES, "hidden") if key in waybar.OPTIONAL_MODULES else waybar.MODULE_ZONES)
            for key in waybar.MODULE_KEYS
        }
        order_index = controls["module_order"].get_selected()
        order_choices = ("project", "audio_first", "metrics_first", "tray_first", "custom")
        if order_index < 0 or order_index >= len(order_choices):
            raise waybar.WaybarSettingsError("Choose a valid order for the supported modules.")
        values["module_order"] = order_choices[order_index]
        values["module_sequence"] = (
            list(self.waybar_module_sequence)
            if values["module_order"] == "custom"
            else list(waybar.MODULE_ORDER_PRESETS[values["module_order"]])
        )
        values["module_positions"] = {}
        for key, options in choices.items():
            index = controls[f"module_{key}"].get_selected()
            if index >= len(options):
                raise waybar.WaybarSettingsError(f"Choose a valid location for the {key} module.")
            values["module_positions"][key] = options[index]
        return waybar.normalize_preferences(
            values,
            fonts=self.waybar_fonts,
            nerd_font=self.waybar_nerd_font,
        )

    def waybar_module_order_changed(self, *_args):
        selected = self.waybar_controls["module_order"].get_selected()
        profiles = ("project", "audio_first", "metrics_first", "tray_first")
        if 0 <= selected < len(profiles):
            self.waybar_module_sequence = list(waybar.MODULE_ORDER_PRESETS[profiles[selected]])

    def move_waybar_module(self, direction):
        try:
            preferences = self._read_waybar_controls()
            selected = self.waybar_controls["sequence_module"].get_selected()
            if selected < 0 or selected >= len(waybar.MODULE_KEYS):
                raise waybar.WaybarSettingsError("Choose a module to reorder.")
            key = waybar.MODULE_KEYS[selected]
            moved = waybar.move_module(
                preferences["module_sequence"],
                preferences["module_positions"],
                key,
                direction,
            )
            if moved == preferences["module_sequence"]:
                position = "beginning" if direction < 0 else "end"
                self._update_status(
                    f"{key.replace('_', ' ').title()} is already at the {position} of its group."
                )
                return
            self.waybar_module_sequence = moved
            was_syncing = self._syncing_controls
            self._syncing_controls = True
            try:
                self.waybar_controls["module_order"].set_selected(4)
            finally:
                self._syncing_controls = was_syncing
            self.preview_waybar()
            zone = preferences["module_positions"][key]
            self.waybar_sequence_status.set_text(
                f"{key.replace('_', ' ').title()} moved within the {zone} group and was applied immediately."
            )
            self.apply_waybar()
        except (waybar.WaybarSettingsError, OSError, ValueError) as exc:
            self._update_status(f"Could not reorder the Waybar module: {exc}")

    def apply_waybar_layout_preset(self, *_args):
        preset_names = ("balanced", "compact", "metrics", "minimal")
        index = self.waybar_preset_selector.get_selected()
        if index < 0 or index >= len(preset_names):
            self._update_status("Choose a valid Waybar layout preset.")
            return
        try:
            current = self._read_waybar_controls()
            selected = waybar.apply_layout_preset(preset_names[index], current)
            self._set_waybar_controls(selected)
            self.preview_waybar()
            self.apply_waybar()
            self._update_status(
                f"{preset_names[index].title()} layout saved and applied immediately."
            )
        except (waybar.WaybarSettingsError, OSError, ValueError) as exc:
            self._update_status(f"Could not load the Waybar layout preset: {exc}")

    def preview_waybar(self, *_args):
        if self.waybar_preview is None:
            return
        try:
            preferences = self._read_waybar_controls()
            theme = waybar._resolved_theme(str(preferences["theme"]))
        except (waybar.WaybarSettingsError, OSError, ValueError) as exc:
            self._update_status(f"Waybar preview unavailable: {exc}")
            return
        Gtk = self.Gtk
        vertical = preferences["position"] in {"left", "right"}
        self.waybar_preview.set_orientation(
            Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL
        )
        self.waybar_preview.set_spacing(int(preferences["spacing"]))
        child = self.waybar_preview.get_first_child()
        while child is not None:
            following = child.get_next_sibling()
            self.waybar_preview.remove(child)
            child = following
        clock_labels = {
            "standard_24": "Tue 18:30",
            "standard_12": "Tue 06:30 PM",
            "compact_24": "18:30",
            "long_24": "Tuesday 18:30",
        }
        preview_samples = {
            "launcher": "MENU",
            "workspaces": "1   2   3",
            "window": "Desktop",
            "clock": clock_labels[preferences["clock_format"]],
            "media": "♫ Artist — Track",
            "cpu": "CPU 24%",
            "memory": "RAM 41%",
            "temperature": "TEMP 48°C",
            "disk": "SSD 37%",
            "network": "NET ↑12 ↓48",
            "bluetooth": "BT 1",
            "audio": "OUT Speakers · MIC",
            "notifications": "○",
            "language": "KB us",
            "idle": "IDLE OFF",
            "updates": "↑",
            "tray": "Tray",
        }
        module_labels = {
            key: (preview_samples[key], waybar.MODULE_IDS[key])
            for key in waybar.MODULE_KEYS
        }
        groups = {"left": [], "center": [], "right": []}
        for key in preferences["module_sequence"]:
            zone = preferences["module_positions"][key]
            if zone != "hidden":
                groups[zone].append(module_labels[key])
        # Keep each group vertical in the Settings preview. A real top/bottom
        # Waybar is horizontal, but squeezing every sample into one long row here
        # causes labels to collide at ordinary window widths.
        from gi.repository import Pango

        group_orientation = Gtk.Orientation.VERTICAL
        for zone in ("left", "center", "right"):
            group = Gtk.Box(orientation=group_orientation, spacing=6)
            group.set_hexpand(True)
            group.add_css_class("waybar-preview-group")
            zone_title = Gtk.Label(label=zone.title())
            zone_title.add_css_class("waybar-preview-zone-title")
            group.append(zone_title)
            for value, module_key in groups[zone]:
                label = Gtk.Label(label=value, xalign=0, wrap=True)
                label.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
                label.set_hexpand(True)
                label.set_halign(Gtk.Align.FILL)
                label.add_css_class("waybar-preview-item")
                if module_key == "workspaces":
                    label.add_css_class("waybar-preview-workspaces")
                if module_key == "audio":
                    label.add_css_class("waybar-preview-audio")
                if preferences["icon_style"] == "nerd" and module_key in {"cpu", "memory"}:
                    label.add_css_class("waybar-preview-nerd")
                group.append(label)
            self.waybar_preview.append(group)
        background, foreground, surface, accent, _secondary = _settings_preview_palette(theme)
        font_family = preferences["font_family"]
        font_size = int(preferences["font_size"])
        module_padding = int(preferences["module_padding"])
        corner_radius = int(preferences["corner_radius"])
        surface_style = preferences["surface_style"]
        group_background = "transparent"
        group_border = "transparent"
        item_background = "transparent"
        workspace_background = "transparent"
        preview_radius = corner_radius
        preview_background = background
        if surface_style == "capsule":
            workspace_background = surface
            group_background = surface
            group_border = accent
            item_background = surface
        elif surface_style == "flat":
            group_background = "rgba(255,255,255,0.08)" if theme == "dark" else "rgba(0,0,0,0.04)"
            group_border = "rgba(255,255,255,0.18)" if theme == "dark" else "rgba(0,0,0,0.14)"
            item_background = group_background
            workspace_background = group_background
            preview_radius = 4
        elif surface_style == "translucent":
            preview_background = (
                "rgba(12,12,12,0.48)" if theme == "dark"
                else "rgba(246,246,246,0.62)"
            )
            group_background = (
                "rgba(255,255,255,0.16)" if theme == "dark"
                else "rgba(255,255,255,0.68)"
            )
            group_border = "rgba(255,255,255,0.24)" if theme == "dark" else "rgba(0,0,0,0.15)"
            item_background = group_background
            workspace_background = group_background
            preview_radius = 14
        elif surface_style == "islands":
            preview_background = "transparent"
            group_background = "rgba(255,255,255,0.12)" if theme == "dark" else "rgba(255,255,255,0.78)"
            group_border = "rgba(255,255,255,0.20)" if theme == "dark" else "rgba(0,0,0,0.12)"
            item_background = group_background
            workspace_background = group_background
            preview_radius = 18
        elif surface_style == "outline":
            preview_background = "transparent"
            group_background = "transparent"
            group_border = "rgba(255,255,255,0.34)" if theme == "dark" else "rgba(0,0,0,0.24)"
            item_background = "transparent"
            workspace_background = "transparent"
            preview_radius = 10
        elif surface_style == "compact":
            group_background = "rgba(255,255,255,0.065)" if theme == "dark" else "rgba(0,0,0,0.035)"
            group_border = "rgba(255,255,255,0.10)" if theme == "dark" else "rgba(0,0,0,0.10)"
            item_background = group_background
            workspace_background = group_background
            preview_radius = 6
        css = (
            f'.waybar-preview {{ background: {preview_background}; color: {foreground}; '
            f'border: 1px solid {accent}; border-radius: {preview_radius}px; padding: 10px; '
            f'font-family: "{font_family}"; font-size: {font_size}px; }} '
            f'.waybar-preview-group {{ background: {group_background}; border: 1px solid {group_border}; '
            f'border-radius: {preview_radius}px; padding: 5px; }} '
            f'.waybar-preview-zone-title {{ font-size: 10px; opacity: 0.7; }} '
            f'.waybar-preview-item {{ background: {item_background}; padding: 4px {module_padding}px; '
            f'border-radius: {preview_radius}px; }} '
            f'.waybar-preview-workspaces {{ background: {workspace_background}; }} '
            f'.waybar-preview-audio {{ color: {accent}; }} '
            f'.waybar-preview-nerd {{ font-family: "{self.waybar_nerd_font}", "{font_family}", sans-serif; }}'
        )
        if self.waybar_preview_css is None:
            self.waybar_preview_css = Gtk.CssProvider()
            Gtk.StyleContext.add_provider_for_display(
                self._display(), self.waybar_preview_css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1
            )
        self.waybar_preview_css.load_from_string(css)
        self._update_status(
            f"Waybar preview: {theme.title()} palette, {preferences['position']} position, "
            f"{preferences['thickness']} px thickness, {module_padding} px module padding, "
            f"{corner_radius} px corner radius, {font_family} {font_size} px."
        )

    def apply_waybar_surface_style(self, *_args):
        """Apply a visual theme without touching the user's existing module config."""
        try:
            preferences = self._read_waybar_controls()
            result = waybar.apply_surface_style(
                preferences,
                root=ROOT,
                fonts=self.waybar_fonts,
                nerd_font=self.waybar_nerd_font,
            )
            self.waybar_preferences = preferences
            self.preview_waybar()
            reload_message = "Waybar reloaded." if result["reloaded"] else "Stylesheets saved; Waybar will use them on its next start."
            self._update_status(
                f"Waybar {preferences['surface_style'].title()} theme applied. "
                f"Your module layout and config.jsonc were not changed. {reload_message}"
            )
        except (waybar.WaybarSettingsError, OSError, ValueError) as exc:
            self._update_status(f"Waybar visual theme was not applied: {exc}")

    def apply_waybar(self, *_args):
        try:
            preferences = self._read_waybar_controls()
            result = waybar.apply_settings(
                preferences,
                root=ROOT,
                fonts=self.waybar_fonts,
                nerd_font=self.waybar_nerd_font,
            )
            self.waybar_preferences = preferences
            reload_message = "Waybar reloaded." if result["reloaded"] else "Saved; Waybar will use these settings when next started."
            self._update_status(
                f"Waybar settings applied ({result['theme']} palette, {result['position']} position). {reload_message}"
            )
        except (waybar.WaybarSettingsError, OSError, ValueError) as exc:
            self._update_status(f"Waybar settings were not applied: {exc}")

    def restore_waybar_defaults(self, *_args):
        preferences = waybar.default_preferences()
        if self.waybar_fonts:
            preferences["font_family"] = self.waybar_fonts[0]
        if not self.waybar_fonts:
            self._update_status("Restore defaults is unavailable until fontconfig reports an installed supported font.")
            return
        self._set_waybar_controls(preferences)
        self.preview_waybar()
        self.apply_waybar()

    def _build_hyprland_page(self):
        Gtk = self.Gtk
        page = self._page_shell(
            "Hyprland Studio",
            "Adjust window layout, opacity and motion. Every change is applied to Hyprland immediately; the managed Lua module and live compositor values are verified, with automatic rollback on failure.",
        )
        layout = self._card(
            "Window layout",
            "Choose the tiling model and tune the spacing between windows and screen edges.",
        )
        grid = Gtk.Grid(column_spacing=16, row_spacing=10)
        grid.set_hexpand(True)
        self.hyprland_controls["layout"] = Gtk.DropDown.new_from_strings(["Dwindle", "Master"])
        specs = (
            ("Layout", "layout"),
            ("Inner gaps", "gaps_in"),
            ("Outer gaps", "gaps_out"),
            ("Border width", "border_size"),
        )
        self.hyprland_controls["gaps_in"] = Gtk.SpinButton.new_with_range(0, 20, 1)
        self.hyprland_controls["gaps_out"] = Gtk.SpinButton.new_with_range(0, 40, 1)
        self.hyprland_controls["border_size"] = Gtk.SpinButton.new_with_range(0, 6, 1)
        for row_index, (label, key) in enumerate(specs):
            control = self.hyprland_controls[key]
            control.set_hexpand(True)
            grid.attach(self._label(label), 0, row_index, 1, 1)
            grid.attach(control, 1, row_index, 1, 1)
        layout.append(grid)
        page.append(layout)

        appearance_card = self._card(
            "Window appearance",
            "Set rounded corners and active/inactive opacity. Opacity changes are limited to 0.60–1.00 in 0.05 steps.",
        )
        appearance_grid = Gtk.Grid(column_spacing=16, row_spacing=10)
        appearance_grid.set_hexpand(True)
        self.hyprland_controls["rounding"] = Gtk.SpinButton.new_with_range(0, 24, 1)
        self.hyprland_controls["active_opacity"] = Gtk.SpinButton.new_with_range(0.60, 1.00, 0.05)
        self.hyprland_controls["inactive_opacity"] = Gtk.SpinButton.new_with_range(0.60, 1.00, 0.05)
        self.hyprland_controls["active_opacity"].set_digits(2)
        self.hyprland_controls["inactive_opacity"].set_digits(2)
        for row_index, (label, key) in enumerate((
            ("Corner radius", "rounding"),
            ("Active window opacity", "active_opacity"),
            ("Inactive window opacity", "inactive_opacity"),
        )):
            control = self.hyprland_controls[key]
            control.set_hexpand(True)
            appearance_grid.attach(self._label(label), 0, row_index, 1, 1)
            appearance_grid.attach(control, 1, row_index, 1, 1)
        appearance_card.append(appearance_grid)
        page.append(appearance_card)

        animation_card = self._card(
            "Animation behavior",
            "Balanced keeps motion subtle. Expressive adds curated window and workspace transitions. Reduced motion disables the global animation tree. Duration is measured in 100 ms units.",
        )
        animation_grid = Gtk.Grid(column_spacing=16, row_spacing=10)
        animation_grid.set_hexpand(True)
        self.hyprland_controls["animation_preset"] = Gtk.DropDown.new_from_strings([
            "Balanced", "Expressive", "Reduced motion"
        ])
        self.hyprland_controls["animation_speed"] = Gtk.SpinButton.new_with_range(3, 15, 1)
        animation_grid.attach(self._label("Preset"), 0, 0, 1, 1)
        animation_grid.attach(self.hyprland_controls["animation_preset"], 1, 0, 1, 1)
        animation_grid.attach(self._label("Duration (×100 ms)"), 0, 1, 1, 1)
        animation_grid.attach(self.hyprland_controls["animation_speed"], 1, 1, 1, 1)
        self.hyprland_controls["animation_preset"].connect(
            "notify::selected", self.animation_preset_changed
        )
        animation_card.append(animation_grid)
        page.append(animation_card)

        page.append(self._build_hyprland_monitor_card())
        page.append(self._build_hyprland_input_card())

        preview_card = self._card(
            "Window preview",
            "A live schematic of active and inactive window settings.",
        )
        self.hyprland_preview = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.hyprland_preview.set_hexpand(True)
        for title, css_class in (
            ("Active window", "hyprland-preview-active"),
            ("Inactive window", "hyprland-preview-inactive"),
        ):
            sample = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            sample.add_css_class(css_class)
            sample.append(self._label(title, True))
            sample.append(self._label("Application content"))
            self.hyprland_preview.append(sample)
        preview_card.append(self.hyprland_preview)
        page.append(preview_card)

        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.hyprland_restore_button = self._button("Restore defaults", self.restore_hyprland_defaults)
        actions.append(self.hyprland_restore_button)
        page.append(actions)
        page.append(self._label(
            "Window, display, pointer and touchpad changes are validated, saved with a dated backup, reloaded and verified against the running compositor. Failed changes restore the last-known-good module and preferences. Keyboard shortcuts are edited on the separate Keybindings page.",
            css_class="settings-status",
        ))
        if self.hyprland_load_error:
            page.append(self._label(
                f"Saved Hyprland preferences could not be loaded: {self.hyprland_load_error}",
                css_class="settings-status",
            ))
        self._set_hyprland_controls(self.hyprland_preferences)
        for key, control in self.hyprland_controls.items():
            signal = "value-changed" if key in {"gaps_in", "gaps_out", "border_size", "rounding", "active_opacity", "inactive_opacity", "animation_speed"} else "notify::selected"
            self._connect_live_control(control, signal, self._on_hyprland_control_changed)
        self.preview_hyprland()
        return page

    def _build_hyprland_monitor_card(self):
        Gtk = self.Gtk
        card = self._card(
            "Displays",
            "Choose a connected output, select a mode reported by that display, and tune refresh rate, scaling and automatic placement. Settings applies each change immediately and restores the previous profile if verification fails.",
        )
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.hyprland_monitor_dropdown = Gtk.DropDown.new_from_strings(["Detecting displays…"])
        self.hyprland_monitor_dropdown.set_hexpand(True)
        top.append(self._setting_field("Connected display", self.hyprland_monitor_dropdown))
        self.hyprland_monitor_refresh_button = self._button("Refresh", self.refresh_hyprland_monitors)
        top.append(self.hyprland_monitor_refresh_button)
        card.append(top)
        grid = Gtk.Grid(column_spacing=14, row_spacing=10)
        self.hyprland_monitor_mode_dropdown = Gtk.DropDown.new_from_strings(["Detecting modes…"])
        self.hyprland_monitor_scale = Gtk.DropDown.new_from_strings(["Select a mode first"])
        self.hyprland_monitor_position = Gtk.DropDown.new_from_strings([
            "Automatic", "Place to the right", "Place to the left"
        ])
        grid.attach(self._setting_field("Resolution and refresh rate", self.hyprland_monitor_mode_dropdown), 0, 0, 1, 1)
        grid.attach(self._setting_field("Display scale", self.hyprland_monitor_scale), 1, 0, 1, 1)
        grid.attach(self._setting_field("Position", self.hyprland_monitor_position), 0, 1, 2, 1)
        card.append(grid)
        self.hyprland_monitor_status = self._label(
            "Display inventory has not been read yet.", css_class="settings-status"
        )
        card.append(self.hyprland_monitor_status)
        self.hyprland_monitor_dropdown.connect("notify::selected", self._on_hyprland_monitor_selected)
        self.hyprland_monitor_mode_dropdown.connect("notify::selected", self._on_hyprland_monitor_mode_selected)
        self.hyprland_monitor_scale.connect("notify::selected", self.apply_hyprland_monitor)
        self.hyprland_monitor_position.connect("notify::selected", self.apply_hyprland_monitor)
        self.refresh_hyprland_monitors()
        return card

    def _build_hyprland_input_card(self):
        Gtk = self.Gtk
        card = self._card(
            "Pointer and touchpad",
            "Tune pointer sensitivity and acceleration, left-handed mouse buttons, natural scrolling, tap-to-click and disable-while-typing. Touchpad options are retained even when a touchpad is not currently connected.",
        )
        grid = Gtk.Grid(column_spacing=14, row_spacing=10)
        self.hyprland_input_controls["sensitivity"] = Gtk.SpinButton.new_with_range(-1.00, 1.00, 0.05)
        self.hyprland_input_controls["sensitivity"].set_digits(2)
        self.hyprland_input_controls["accel_profile"] = Gtk.DropDown.new_from_strings(["Adaptive", "Flat"])
        self.hyprland_input_controls["left_handed"] = Gtk.Switch()
        grid.attach(self._setting_field("Pointer sensitivity", self.hyprland_input_controls["sensitivity"]), 0, 0, 1, 1)
        grid.attach(self._setting_field("Acceleration profile", self.hyprland_input_controls["accel_profile"]), 1, 0, 1, 1)
        grid.attach(self._setting_field("Left-handed mouse", self.hyprland_input_controls["left_handed"]), 0, 1, 1, 1)
        card.append(grid)
        touchpad_grid = Gtk.Grid(column_spacing=14, row_spacing=8)
        for row, (key, label) in enumerate((
            ("touchpad_natural_scroll", "Natural scrolling"),
            ("tap_to_click", "Tap to click"),
            ("disable_while_typing", "Disable touchpad while typing"),
        )):
            switch = Gtk.Switch()
            self.hyprland_input_controls[key] = switch
            touchpad_grid.attach(self._setting_field(label, switch), 0, row, 1, 1)
        card.append(touchpad_grid)
        self.hyprland_input_status = self._label(
            "Input settings apply immediately and are verified against the running compositor.",
            css_class="settings-status",
        )
        card.append(self.hyprland_input_status)
        self._set_hyprland_input_controls(self.hyprland_preferences["input"])
        for key, control in self.hyprland_input_controls.items():
            signal = "value-changed" if key == "sensitivity" else (
                "notify::selected" if key == "accel_profile" else "notify::active"
            )
            self._connect_live_control(control, signal, self.apply_hyprland_input)
        return card

    def _selected_hyprland_monitor(self):
        selected = self.hyprland_monitor_dropdown.get_selected()
        if selected >= len(self.hyprland_monitor_inventory):
            return None
        return self.hyprland_monitor_inventory[selected]

    def refresh_hyprland_monitors(self, *_args):
        if self.hyprland_monitor_dropdown is None:
            return
        if self.hyprland_busy or self.hyprland_monitor_refresh_busy:
            return
        from gi.repository import GLib

        previous = self._selected_hyprland_monitor()
        previous_name = previous["output"] if previous else None
        self.hyprland_monitor_refresh_busy = True
        self._set_hyprland_controls_sensitive(False)
        self._update_status("Reading connected-display information in the background…")

        def worker():
            try:
                inventory = hyprland.get_connected_monitors()
                error = ""
            except Exception as exc:
                inventory = []
                error = f"{type(exc).__name__}: {exc}"
            GLib.idle_add(self._finish_hyprland_monitor_refresh, inventory, error, previous_name)

        try:
            threading.Thread(
                target=worker,
                name="settings-hyprland-monitor-refresh",
                daemon=True,
            ).start()
        except (OSError, RuntimeError) as exc:
            self._finish_hyprland_monitor_refresh([], f"Could not start the background query: {exc}", previous_name)

    def _finish_hyprland_monitor_refresh(self, inventory, error, previous_name):
        self.hyprland_monitor_refresh_busy = False
        self._syncing_controls = True
        try:
            if error:
                self.hyprland_monitor_inventory = []
                self.hyprland_monitor_dropdown.set_model(
                    self.Gtk.StringList.new(["Display inventory unavailable"])
                )
                self.hyprland_monitor_dropdown.set_selected(0)
                self.hyprland_monitor_status.set_text(
                    f"Display inventory unavailable: {error}"
                )
            elif not inventory:
                self.hyprland_monitor_inventory = []
                self.hyprland_monitor_dropdown.set_model(
                    self.Gtk.StringList.new(["No connected displays"])
                )
                self.hyprland_monitor_dropdown.set_selected(0)
                self.hyprland_monitor_mode_dropdown.set_model(
                    self.Gtk.StringList.new(["No available modes"])
                )
                self.hyprland_monitor_scale_values = []
                self.hyprland_monitor_scale.set_model(
                    self.Gtk.StringList.new(["No compatible scales"])
                )
                self.hyprland_monitor_status.set_text(
                    "No connected displays were reported by Hyprland."
                )
            else:
                self.hyprland_monitor_inventory = inventory
                labels = [
                    f"{item['output']} — {item['width']}×{item['height']} @ {item['refresh_rate']:.3f} Hz"
                    + ("" if item["enabled"] else " — disabled")
                    for item in inventory
                ]
                self.hyprland_monitor_dropdown.set_model(self.Gtk.StringList.new(labels))
                index = next(
                    (i for i, item in enumerate(inventory) if item["output"] == previous_name),
                    0,
                )
                self.hyprland_monitor_dropdown.set_selected(index)
                self._load_selected_hyprland_monitor()
        except (hyprland.HyprlandSettingsError, OSError, ValueError) as exc:
            self.hyprland_monitor_inventory = []
            self.hyprland_monitor_status.set_text(
                f"Display inventory could not be rendered: {exc}"
            )
        finally:
            self._syncing_controls = False
            self._set_hyprland_controls_sensitive(True)
            if error or not self.hyprland_monitor_inventory:
                for control in (
                    self.hyprland_monitor_dropdown,
                    self.hyprland_monitor_mode_dropdown,
                    self.hyprland_monitor_scale,
                    self.hyprland_monitor_position,
                ):
                    control.set_sensitive(False)
        return False

    def _on_hyprland_monitor_selected(self, *_args):
        if self._syncing_controls:
            return
        self._load_selected_hyprland_monitor()

    def _load_selected_hyprland_monitor(self):
        monitor = self._selected_hyprland_monitor()
        if monitor is None:
            return
        saved = next(
            (item for item in self.hyprland_preferences["monitors"] if item["output"] == monitor["output"]),
            None,
        )
        mode = saved["mode"] if saved and saved["mode"] in monitor["available_modes"] else monitor["current_mode"]
        scale = saved["scale"] if saved else monitor["scale"]
        position = saved["position"] if saved else "auto"
        self._syncing_controls = True
        try:
            modes = monitor["available_modes"]
            self.hyprland_monitor_mode_dropdown.set_model(self.Gtk.StringList.new(modes))
            self.hyprland_monitor_mode_dropdown.set_selected(modes.index(mode) if mode in modes else 0)
            selected_mode = self.hyprland_monitor_mode_dropdown.get_selected()
            self._set_hyprland_monitor_scale_options(modes[selected_mode], float(scale))
            self.hyprland_monitor_position.set_selected({"auto": 0, "auto-right": 1, "auto-left": 2}[position])
            self.hyprland_monitor_status.set_text(
                f"{monitor['output']}: {len(modes)} available modes. Changes are persistent and apply immediately."
            )
        finally:
            self._syncing_controls = False

    def _set_hyprland_monitor_scale_options(self, mode, preferred_scale):
        values = hyprland.available_monitor_scales(mode)
        if not values:
            raise hyprland.HyprlandSettingsError("No compatible display scale is available.")
        self.hyprland_monitor_scale_values = values
        labels = [f"{value:.2f}" for value in values]
        self.hyprland_monitor_scale.set_model(self.Gtk.StringList.new(labels))
        index = next(
            (i for i, value in enumerate(values) if abs(value - preferred_scale) < 1e-7),
            next((i for i, value in enumerate(values) if abs(value - 1.0) < 1e-7), 0),
        )
        self.hyprland_monitor_scale.set_selected(index)

    def _on_hyprland_monitor_mode_selected(self, *_args):
        if self._syncing_controls:
            return
        monitor = self._selected_hyprland_monitor()
        if monitor is None:
            return
        modes = monitor["available_modes"]
        mode_index = self.hyprland_monitor_mode_dropdown.get_selected()
        if mode_index >= len(modes):
            return
        scale_index = self.hyprland_monitor_scale.get_selected()
        preferred = (
            self.hyprland_monitor_scale_values[scale_index]
            if scale_index < len(self.hyprland_monitor_scale_values)
            else float(monitor["scale"])
        )
        was_syncing = self._syncing_controls
        self._syncing_controls = True
        try:
            self._set_hyprland_monitor_scale_options(modes[mode_index], preferred)
        except hyprland.HyprlandSettingsError as exc:
            self.hyprland_monitor_status.set_text(str(exc))
            return
        finally:
            self._syncing_controls = was_syncing
        self.apply_hyprland_monitor()

    def apply_hyprland_monitor(self, *_args):
        if self._syncing_controls:
            return
        monitor = self._selected_hyprland_monitor()
        if monitor is None:
            return
        mode_index = self.hyprland_monitor_mode_dropdown.get_selected()
        position_index = self.hyprland_monitor_position.get_selected()
        modes = monitor["available_modes"]
        if mode_index >= len(modes) or position_index not in (0, 1, 2):
            self.hyprland_monitor_status.set_text("Choose a valid display mode and position.")
            return
        scale_index = self.hyprland_monitor_scale.get_selected()
        if scale_index >= len(self.hyprland_monitor_scale_values):
            self.hyprland_monitor_status.set_text("Choose a compatible display scale.")
            return
        profile = {
            "output": monitor["output"],
            "mode": modes[mode_index],
            "position": ("auto", "auto-right", "auto-left")[position_index],
            "scale": self.hyprland_monitor_scale_values[scale_index],
        }
        try:
            profiles = [
                item for item in self.hyprland_preferences["monitors"]
                if item["output"] != monitor["output"]
            ]
            profiles.append(profile)
            preferences = hyprland.normalize_preferences({
                **self.hyprland_preferences, "monitors": profiles
            })
        except (hyprland.HyprlandSettingsError, OSError, ValueError) as exc:
            self.hyprland_monitor_status.set_text(f"Display selection was not accepted: {exc}")
            self._load_selected_hyprland_monitor()
            return

        def complete(_result, error):
            if error:
                self._load_selected_hyprland_monitor()
                self.hyprland_monitor_status.set_text(f"Display change rolled back: {error}")
                return
            self.hyprland_preferences = preferences
            self.hyprland_monitor_status.set_text(
                f"{monitor['output']} applied and verified: {profile['mode']}, "
                f"scale {profile['scale']:.2f}, {profile['position']}."
            )
            self._update_status(f"Display {monitor['output']} updated and verified.")
            self.refresh_hyprland_monitors()

        self._run_hyprland_operation(
            lambda: hyprland.apply_settings(preferences),
            f"Applying {profile['mode']} to {monitor['output']} in the background…",
            complete,
        )

    def _set_hyprland_input_controls(self, preferences):
        was_syncing = self._syncing_controls
        self._syncing_controls = True
        try:
            self.hyprland_input_controls["sensitivity"].set_value(float(preferences["sensitivity"]))
            self.hyprland_input_controls["accel_profile"].set_selected(
                0 if preferences["accel_profile"] == "adaptive" else 1
            )
            for key in ("left_handed", "touchpad_natural_scroll", "tap_to_click", "disable_while_typing"):
                self.hyprland_input_controls[key].set_active(bool(preferences[key]))
        finally:
            self._syncing_controls = was_syncing

    def apply_hyprland_input(self, *_args):
        if self._syncing_controls:
            return
        selected = self.hyprland_input_controls["accel_profile"].get_selected()
        if selected not in (0, 1):
            self.hyprland_input_status.set_text("Choose Adaptive or Flat acceleration.")
            return
        values = {
            "sensitivity": round(self.hyprland_input_controls["sensitivity"].get_value(), 2),
            "accel_profile": ("adaptive", "flat")[selected],
            "left_handed": self.hyprland_input_controls["left_handed"].get_active(),
            "touchpad_natural_scroll": self.hyprland_input_controls["touchpad_natural_scroll"].get_active(),
            "tap_to_click": self.hyprland_input_controls["tap_to_click"].get_active(),
            "disable_while_typing": self.hyprland_input_controls["disable_while_typing"].get_active(),
        }
        try:
            preferences = hyprland.normalize_preferences({
                **self.hyprland_preferences, "input": values
            })
        except (hyprland.HyprlandSettingsError, OSError, ValueError) as exc:
            self._set_hyprland_input_controls(self.hyprland_preferences["input"])
            self.hyprland_input_status.set_text(f"Input preferences were not accepted: {exc}")
            return

        def complete(_result, error):
            if error:
                self._set_hyprland_input_controls(self.hyprland_preferences["input"])
                self.hyprland_input_status.set_text(f"Input change rolled back: {error}")
                return
            self.hyprland_preferences = preferences
            self.hyprland_input_status.set_text("Pointer and touchpad preferences applied and verified.")
            self._update_status("Input preferences updated.")

        self._run_hyprland_operation(
            lambda: hyprland.apply_settings(preferences),
            "Applying and verifying pointer/touchpad preferences in the background…",
            complete,
        )

    def _build_hyprland_keybindings_card(self):
        Gtk = self.Gtk
        card = self._card(
            "Keyboard and mouse controls",
            "Search and edit each shortcut. Enter a new key combination and press Enter to save it and reload Hyprland. Duplicate or unsupported shortcuts are rejected; failed reloads roll back. Test the new shortcut in your session.",
        )
        try:
            bindings = keybindings.load_keybindings(ROOT, home=Path.home())
        except (keybindings.KeybindingError, OSError) as exc:
            card.append(self._label(
                f"Shortcut reference unavailable: {exc}",
                css_class="settings-status",
            ))
            return card

        search = Gtk.SearchEntry()
        search.set_placeholder_text("Search shortcut, action or category")
        card.append(search)
        count = self._label(f"{len(bindings)} editable controls", css_class="settings-status")
        card.append(count)
        listing = Gtk.ListBox()
        listing.set_selection_mode(Gtk.SelectionMode.NONE)
        rows = []
        for binding in bindings:
            item = Gtk.ListBoxRow()
            item.set_selectable(False)
            item.set_activatable(False)
            line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
            shortcut = Gtk.Entry()
            shortcut.set_text(binding.shortcut)
            shortcut.set_placeholder_text("SUPER + SHIFT + P")
            shortcut.set_tooltip_text("Type modifiers + key, then press Enter to save and reload Hyprland.")
            shortcut.set_width_chars(22)
            shortcut.set_hexpand(False)
            shortcut.connect("activate", self.apply_keybinding_edit, binding.binding_id)
            detail = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            detail.set_hexpand(True)
            detail.append(self._label(binding.action, True))
            detail.append(self._label(binding.category, css_class="dim-label"))
            line.append(shortcut)
            line.append(detail)
            item.set_child(line)
            listing.append(item)
            searchable = " ".join((binding.shortcut, binding.action, binding.category)).casefold()
            rows.append((item, searchable, shortcut))

        def filter_rows(entry):
            query = entry.get_text().casefold().strip()
            visible = 0
            for item, searchable, _editor in rows:
                matches = not query or query in searchable
                item.set_visible(matches)
                visible += int(matches)
            count.set_text(f"{visible} of {len(rows)} controls")

        search.connect("search-changed", filter_rows)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_min_content_height(300)
        scroll.set_max_content_height(460)
        scroll.set_child(listing)
        card.append(scroll)
        return card

    def apply_keybinding_edit(self, entry, binding_id):
        try:
            message = keybindings.apply_binding(
                binding_id, entry.get_text().strip(), home=Path.home()
            )
            current = next(
                item for item in keybindings.load_keybindings(home=Path.home())
                if item.binding_id == binding_id
            )
            entry.set_text(current.shortcut)
            self._update_status(f"{current.action}: {message}")
        except (keybindings.KeybindingError, OSError, ValueError) as exc:
            self._update_status(f"Keybinding unchanged: {exc}")
            try:
                current = next(
                    item for item in keybindings.load_keybindings(ROOT, home=Path.home())
                    if item.binding_id == binding_id
                )
                entry.set_text(current.shortcut)
            except (keybindings.KeybindingError, OSError, StopIteration):
                pass

    def _set_hyprland_controls(self, preferences):
        was_syncing = self._syncing_controls
        self._syncing_controls = True
        try:
            controls = self.hyprland_controls
            controls["layout"].set_selected(0 if preferences["layout"] == "dwindle" else 1)
            for key in ("gaps_in", "gaps_out", "border_size", "rounding", "active_opacity", "inactive_opacity"):
                controls[key].set_value(float(preferences[key]))
            presets = {"balanced": 0, "expressive": 1, "reduced_motion": 2}
            controls["animation_preset"].set_selected(presets[preferences["animation_preset"]])
            controls["animation_speed"].set_value(float(preferences["animation_speed"]))
            self.animation_preset_changed()
        finally:
            self._syncing_controls = was_syncing

    def _hyprland_operation_controls(self):
        controls = [
            *self.hyprland_controls.values(),
            *self.hyprland_input_controls.values(),
            self.hyprland_monitor_dropdown,
            self.hyprland_monitor_mode_dropdown,
            self.hyprland_monitor_scale,
            self.hyprland_monitor_position,
            self.hyprland_monitor_refresh_button,
            self.hyprland_restore_button,
        ]
        unique = []
        seen = set()
        for control in controls:
            if control is not None and id(control) not in seen:
                unique.append(control)
                seen.add(id(control))
        return unique

    def _set_hyprland_controls_sensitive(self, sensitive):
        for control in self._hyprland_operation_controls():
            control.set_sensitive(sensitive)

    def _run_hyprland_operation(self, operation, description, completion):
        """Run slow compositor operations away from GTK's event thread."""
        if self.hyprland_busy or self.hyprland_monitor_refresh_busy:
            self._update_status("A Hyprland operation is already running. Please wait for it to finish.")
            return
        from gi.repository import GLib

        self.hyprland_busy = True
        self._set_hyprland_controls_sensitive(False)
        self._update_status(description)

        def finish(result, error):
            self.hyprland_busy = False
            self._set_hyprland_controls_sensitive(True)
            completion(result, error)
            return False

        def worker():
            try:
                result = operation()
                error = ""
            except Exception as exc:
                result = None
                error = f"{type(exc).__name__}: {exc}"
            GLib.idle_add(finish, result, error)

        try:
            threading.Thread(
                target=worker,
                name="settings-hyprland-operation",
                daemon=True,
            ).start()
        except (OSError, RuntimeError) as exc:
            finish(None, f"Could not start the background operation: {exc}")

    def _on_hyprland_control_changed(self, *_args):
        self.preview_hyprland()
        self.apply_hyprland()

    def _read_hyprland_controls(self):
        selected = self.hyprland_controls["layout"].get_selected()
        if selected not in (0, 1):
            raise hyprland.HyprlandSettingsError("Choose a supported Hyprland layout.")
        values = {
            "layout": ("dwindle", "master")[selected],
            "gaps_in": self.hyprland_controls["gaps_in"].get_value_as_int(),
            "gaps_out": self.hyprland_controls["gaps_out"].get_value_as_int(),
            "border_size": self.hyprland_controls["border_size"].get_value_as_int(),
            "rounding": self.hyprland_controls["rounding"].get_value_as_int(),
            "active_opacity": round(self.hyprland_controls["active_opacity"].get_value(), 2),
            "inactive_opacity": round(self.hyprland_controls["inactive_opacity"].get_value(), 2),
            "animation_preset": ("balanced", "expressive", "reduced_motion")[
                self.hyprland_controls["animation_preset"].get_selected()
                if self.hyprland_controls["animation_preset"].get_selected() in (0, 1, 2) else 0
            ],
            "animation_speed": self.hyprland_controls["animation_speed"].get_value_as_int(),
            "monitors": self.hyprland_preferences["monitors"],
            "input": self.hyprland_preferences["input"],
        }
        return hyprland.normalize_preferences(values)

    def animation_preset_changed(self, *_args):
        preset = self.hyprland_controls["animation_preset"].get_selected()
        speed_control = self.hyprland_controls.get("animation_speed")
        if speed_control is not None:
            speed_control.set_sensitive(preset != 2)

    def preview_hyprland(self, *_args):
        if self.hyprland_preview is None:
            return
        try:
            preferences = self._read_hyprland_controls()
        except (hyprland.HyprlandSettingsError, ValueError) as exc:
            self._update_status(f"Hyprland preview unavailable: {exc}")
            return
        theme = waybar._resolved_theme("system")
        _background, _foreground, _surface, active_accent, secondary_accent = _settings_preview_palette(theme)
        css = (
            f".hyprland-preview-active {{ background: alpha({active_accent}, 0.14); "
            f"border: {preferences['border_size']}px solid {active_accent}; "
            f"border-radius: {preferences['rounding']}px; "
            f"opacity: {preferences['active_opacity']:.2f}; padding: 18px; }} "
            f".hyprland-preview-inactive {{ background: alpha({secondary_accent}, 0.10); "
            f"border: {preferences['border_size']}px solid {secondary_accent}; "
            f"border-radius: {preferences['rounding']}px; "
            f"opacity: {preferences['inactive_opacity']:.2f}; padding: 18px; }}"
        )
        if self.hyprland_preview_css is None:
            self.hyprland_preview_css = self.Gtk.CssProvider()
            self.Gtk.StyleContext.add_provider_for_display(
                self._display(),
                self.hyprland_preview_css,
                self.Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2,
            )
        self.hyprland_preview_css.load_from_string(css)
        self._update_status(
            f"Hyprland preview: {preferences['layout'].title()}, inner/outer gaps "
            f"{preferences['gaps_in']}/{preferences['gaps_out']} px, border "
            f"{preferences['border_size']} px, rounding {preferences['rounding']} px. "
            f"Animation: {preferences['animation_preset'].replace('_', ' ').title()}"
            + (
                ". Motion disabled."
                if preferences["animation_preset"] == "reduced_motion"
                else f", {preferences['animation_speed'] * 100} ms base duration."
            )
        )

    def apply_hyprland(self, *_args):
        try:
            preferences = self._read_hyprland_controls()
        except (hyprland.HyprlandSettingsError, OSError, ValueError) as exc:
            self._update_status(f"Hyprland Studio was not applied: {exc}")
            return

        def complete(_result, error):
            if error:
                self._update_status(f"Hyprland Studio was not applied: {error}")
                return
            self.hyprland_preferences = preferences
            self._set_hyprland_input_controls(preferences["input"])
            if self.hyprland_monitor_inventory:
                self._load_selected_hyprland_monitor()
            self._update_status(
                "Hyprland Studio applied and verified. Settings remained responsive during the compositor operation."
            )

        self._run_hyprland_operation(
            lambda: hyprland.apply_settings(preferences),
            "Applying and verifying Hyprland settings in the background…",
            complete,
        )

    def restore_hyprland_defaults(self, *_args):
        previous = self.hyprland_preferences
        preferences = hyprland.default_preferences()
        self._set_hyprland_controls(preferences)
        self._set_hyprland_input_controls(preferences["input"])
        self.preview_hyprland()

        def complete(_result, error):
            if error:
                self.hyprland_preferences = previous
                self._set_hyprland_controls(previous)
                self._set_hyprland_input_controls(previous["input"])
                self.preview_hyprland()
                self._update_status(
                    f"Hyprland defaults were not restored; the previous settings remain active: {error}"
                )
                if self.hyprland_monitor_inventory:
                    self._load_selected_hyprland_monitor()
                return
            self.hyprland_preferences = preferences
            self._update_status("Hyprland defaults restored and verified.")
            if self.hyprland_monitor_inventory:
                self.refresh_hyprland_monitors()

        self._run_hyprland_operation(
            lambda: hyprland.apply_settings(preferences),
            "Restoring and verifying Hyprland defaults in the background…",
            complete,
        )

    def _build_keybindings_page(self):
        page = self._page_shell(
            "Keybindings",
            "Customize the keyboard shortcuts and mouse gestures used by this desktop. Edit any shortcut field and press Enter to save it, create a dated backup and reload Hyprland immediately. Duplicate or unsupported combinations are rejected; a failed reload restores the previous configuration.",
        )
        page.append(self._build_hyprland_keybindings_card())
        page.append(self._label(
            "Example: SUPER + SHIFT + P. Changes take effect immediately after a successful Hyprland reload.",
            css_class="settings-status",
        ))
        return page

    def _build_notifications_page(self):
        Gtk = self.Gtk
        page = self._page_shell(
            "Notifications",
            "Customize SwayNC notification center and popups. Styling is saved and reloaded immediately; delivery, actions and dismissal remain owned by SwayNC.",
        )
        card = self._card(
            "Notification appearance",
            "Use bounded values for spacing, shape and typography. Wallpaper accents follow the global System/Light/Dark appearance.",
        )
        grid = Gtk.Grid(column_spacing=16, row_spacing=10)
        grid.set_hexpand(True)
        specs = (
            ("Corner radius", "corner_radius", 0, 24, 1, 0),
            ("Border width", "border_width", 0, 4, 1, 0),
            ("Notification padding", "padding", 4, 24, 1, 0),
            ("Font size", "font_size", 10, 18, 1, 0),
            ("Notification spacing", "spacing", 0, 16, 1, 0),
            ("Background opacity", "background_opacity", 0.70, 1.00, 0.05, 2),
        )
        for row_index, (label, key, minimum, maximum, step, digits) in enumerate(specs):
            control = Gtk.SpinButton.new_with_range(minimum, maximum, step)
            control.set_digits(digits)
            control.set_hexpand(True)
            self.notification_controls[key] = control
            grid.attach(self._label(label), 0, row_index, 1, 1)
            grid.attach(control, 1, row_index, 1, 1)
        card.append(grid)
        page.append(card)

        preview_card = self._card(
            "Preview",
            "A local sample of the selected notification styling. Preview does not send a notification or modify the daemon.",
        )
        self.notification_preview = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.notification_preview.add_css_class("notification-preview-center")
        sample = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        sample.add_css_class("notification-preview-card")
        sample.append(self._label("Example notification", css_class="notification-preview-title"))
        sample.append(self._label("This is how notification text and actions will be spaced.", css_class="notification-preview-body"))
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        action = Gtk.Label(label="Open")
        action.add_css_class("notification-preview-action")
        actions.append(action)
        sample.append(actions)
        self.notification_preview.append(sample)
        preview_card.append(self.notification_preview)
        page.append(preview_card)

        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        actions.append(self._button("Restore defaults", self.restore_notification_defaults))
        page.append(actions)
        page.append(self._label(
            "Each edit writes a managed CSS block while preserving unrelated styles, then reloads SwayNC when running. A dated backup is kept before the change.",
            css_class="settings-status",
        ))
        if self.notification_load_error:
            page.append(self._label(
                f"Saved notification preferences could not be loaded: {self.notification_load_error}",
                css_class="settings-status",
            ))
        self._set_notification_controls(self.notification_preferences)
        for control in self.notification_controls.values():
            self._connect_live_control(control, "value-changed", self._on_notification_control_changed)
        self.preview_notifications()
        return page

    def _set_notification_controls(self, preferences):
        was_syncing = self._syncing_controls
        self._syncing_controls = True
        try:
            for key, control in self.notification_controls.items():
                control.set_value(float(preferences[key]))
        finally:
            self._syncing_controls = was_syncing

    def _on_notification_control_changed(self, *_args):
        self.preview_notifications()
        self.apply_notifications()

    def _read_notification_controls(self):
        values = {
            "corner_radius": self.notification_controls["corner_radius"].get_value_as_int(),
            "border_width": self.notification_controls["border_width"].get_value_as_int(),
            "padding": self.notification_controls["padding"].get_value_as_int(),
            "font_size": self.notification_controls["font_size"].get_value_as_int(),
            "spacing": self.notification_controls["spacing"].get_value_as_int(),
            "background_opacity": round(self.notification_controls["background_opacity"].get_value(), 2),
        }
        return notifications.normalize_preferences({"schema": 1, **values})

    def preview_notifications(self, *_args):
        if self.notification_preview is None:
            return
        try:
            preferences = self._read_notification_controls()
            css = notifications.render_preview_css(preferences)
        except (notifications.NotificationSettingsError, appearance.AppearanceError, ValueError) as exc:
            self._update_status(f"Notification preview unavailable: {exc}")
            return
        if self.notification_preview_css is None:
            self.notification_preview_css = self.Gtk.CssProvider()
            self.Gtk.StyleContext.add_provider_for_display(
                self._display(),
                self.notification_preview_css,
                self.Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 3,
            )
        self.notification_preview_css.load_from_string(css)
        self._update_status(
            f"Notification preview: {preferences['corner_radius']} px radius, "
            f"{preferences['padding']} px padding, {preferences['font_size']} px text."
        )

    def apply_notifications(self, *_args):
        try:
            preferences = self._read_notification_controls()
            result = notifications.apply_settings(preferences)
            self.notification_preferences = preferences
            message = "SwayNC styling saved."
            if result["reloaded"]:
                message += " Running SwayNC reloaded its CSS."
            else:
                message += " SwayNC was not running; the style will be used on its next start."
            self._update_status(message)
        except (notifications.NotificationSettingsError, appearance.AppearanceError, OSError, ValueError) as exc:
            self._update_status(f"Notification styling was not applied: {exc}")

    def restore_notification_defaults(self, *_args):
        preferences = notifications.default_preferences()
        self._set_notification_controls(preferences)
        self.preview_notifications()
        self.apply_notifications()

    def _build_updates_page(self):
        Gtk = self.Gtk
        page = self._page_shell(
            "Updates",
            "Check project releases, Arch packages and Flathub applications. Download package updates without installing them; applying updates remains a separate, deliberate action.",
        )
        card = self._card(
            "Update status",
            "Each source is checked independently. Network or source failures are reported without hiding the other results.",
        )
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.updates_button = self._button("Check for updates", self.check_updates)
        self.updates_download_button = self._button("Download available updates", self.download_updates)
        actions.append(self.updates_button)
        actions.append(self.updates_download_button)
        card.append(actions)
        self.updates_checked_label = self._label("Not checked yet.")
        card.append(self.updates_checked_label)
        self.updates_download_status = self._label(
            "Downloads are opt-in. Arch downloads require administrator authorization; Flatpak uses its normal authorization flow."
        )
        card.append(self.updates_download_status)

        auto_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        auto_label = self._label("Automatically download available updates after each manual check")
        auto_label.set_hexpand(True)
        self.updates_auto_switch = Gtk.Switch()
        self.updates_auto_switch.set_active(self.updates_auto_download)
        self.updates_auto_switch.connect("notify::active", self._set_updates_auto_download)
        auto_row.append(auto_label)
        auto_row.append(self.updates_auto_switch)
        card.append(auto_row)
        if self.updates_auto_download_error:
            card.append(self._label(
                f"Automatic-download preference could not be loaded: {self.updates_auto_download_error}",
                css_class="settings-status",
            ))
            self.updates_auto_switch.set_sensitive(False)
        page.append(card)
        for key,title,description in (
            ("project","Project release","Installed version and the latest published GitHub release."),
            ("arch","Arch Linux packages","Pending package updates through pacman-contrib checkupdates."),
            ("flatpak","Flathub applications","Installed Flatpak application refs with available remote updates."),
        ):
            result_card=self._card(title,description)
            result=self._label("Not checked yet.")
            result_card.append(result)
            self.updates_results[key]=result
            page.append(result_card)
        page.append(self._label(
            "Download-only mode never installs, removes or deploys packages. Arch uses checkupdates --download with a separate temporary database; Flatpak uses --no-deploy. No AUR packages are supported. When updates are ready, use the dedicated full-upgrade flow to install them.",
            css_class="settings-status",
        ))
        return page

    def _set_updates_auto_download(self, switch, *_args):
        enabled = bool(switch.get_active())
        try:
            updates.set_auto_download_enabled(enabled)
        except (updates.UpdateCheckError, OSError) as exc:
            switch.set_active(self.updates_auto_download)
            self._update_status(f"Automatic-download preference was not saved: {exc}")
            return
        self.updates_auto_download = enabled
        self._update_status(
            "Automatic download after manual update checks is enabled. Nothing is installed automatically."
            if enabled
            else "Automatic downloads after update checks are disabled."
        )

    def check_updates(self,*_args):
        if self.updates_busy or self.updates_download_busy: return
        self.updates_busy=True
        self.updates_button.set_sensitive(False)
        self.updates_download_button.set_sensitive(False)
        self.updates_checked_label.set_text("Checking GitHub, Arch and Flatpak sources…")
        if self.updates_auto_download:
            self.updates_download_status.set_text("Automatic download is enabled; any available package downloads will start after the check.")
        for label in self.updates_results.values(): label.set_text("Checking…")
        auto_download = self.updates_auto_download
        import threading
        from gi.repository import GLib
        def worker():
            try:
                report=updates.check_updates(ROOT)
                pending = (
                    report.get("arch", {}).get("status") == "updates"
                    or report.get("flatpak", {}).get("status") == "updates"
                )
                if auto_download:
                    report["download"] = (
                        updates.download_updates()
                        if pending
                        else {
                            "status": "none",
                            "message": "No Arch or Flatpak package downloads were needed.",
                            "sources": {},
                        }
                    )
            except Exception as exc:
                report={
                    "checked_at":"",
                    "project":{"status":"error","message":f"Project check failed: {type(exc).__name__}.","items":[]},
                    "arch":{"status":"error","message":"Arch check did not complete.","items":[]},
                    "flatpak":{"status":"error","message":"Flatpak check did not complete.","items":[]},
                }
            GLib.idle_add(self._render_updates_report,report)
        threading.Thread(target=worker,name="settings-update-check",daemon=True).start()

    def download_updates(self,*_args):
        if self.updates_download_busy or self.updates_busy: return
        self.updates_download_busy=True
        self.updates_download_button.set_sensitive(False)
        self.updates_button.set_sensitive(False)
        self.updates_download_status.set_text("Downloading package updates only. Nothing will be installed…")
        import threading
        from gi.repository import GLib
        def worker():
            try:
                result=updates.download_updates()
            except Exception as exc:
                result={"status":"error","message":f"Download did not complete: {type(exc).__name__}.","sources":{}}
            GLib.idle_add(self._render_download_report,result)
        threading.Thread(target=worker,name="settings-update-download",daemon=True).start()

    def _render_download_report(self,report):
        self.updates_download_busy=False
        self.updates_download_button.set_sensitive(True)
        self.updates_button.set_sensitive(True)
        lines=[str(report.get("message","Download operation finished."))]
        for key,title in (
            ("arch","Arch packages"),
            ("flatpak_user","Flatpak user installation"),
            ("flatpak_system","Flatpak system installation"),
        ):
            source=report.get("sources",{}).get(key,{})
            if source:
                lines.append(f"{title}: {source.get('status','unknown')} — {source.get('message','')}")
        self.updates_download_status.set_text("\n".join(lines))
        self._update_status(str(report.get("message","Download operation finished.")))
        return False

    def _render_updates_report(self,report):
        self.updates_busy=False
        self.updates_button.set_sensitive(True)
        self.updates_download_button.set_sensitive(True)
        checked=str(report.get("checked_at",""))[:25]
        self.updates_checked_label.set_text(f"Last checked (UTC): {checked}" if checked else "Check completed with errors.")
        for key in ("project","arch","flatpak"):
            source=report.get(key,{})
            lines=[str(source.get("message",source.get("status","unknown")))]
            if key=="project":
                if source.get("current_version"): lines.append(f"Installed: {source['current_version']}")
                if source.get("latest_version"): lines.append(f"Latest: {source['latest_version']}")
                if source.get("release_name"): lines.append(str(source["release_name"]))
                if source.get("url"): lines.append(str(source["url"]))
                notes=" ".join(str(source.get("release_notes","")).split())
                if notes: lines.append("Release notes: "+notes[:500])
            else:
                items=source.get("items",[])
                for item in items[:20]:
                    if key=="arch": lines.append(f"• {item.get('name','package')}: {item.get('versions','')}")
                    else: lines.append(f"• {item.get('application',item.get('name','application'))} {item.get('version','')} [{item.get('origin','')}]")
                if len(items)>20: lines.append(f"…and {len(items)-20} more.")
            self.updates_results[key].set_text("\n".join(lines))
        if report.get("download"):
            self._render_download_report(report["download"])
        else:
            self._update_status("Update checks finished. No software was installed or deployed.")
        return False


    def _build_sddm_page(self):
        Gtk = self.Gtk
        page = self._page_shell(
            "Login Screen",
            "Customize the SDDM greeter using installed themes. Preview is safe; activate a selected theme explicitly. Font and cursor changes are saved immediately through the restricted administrator helper.",
        )

        theme_card = self._card(
            "Installed greeter theme",
            "Only real theme folders under /usr/share/sddm/themes are listed. No theme is downloaded or installed by this page.",
        )
        self.sddm_themes = sddm.list_themes()
        theme_names = [theme.display_name for theme in self.sddm_themes]
        self.sddm_theme_dropdown = Gtk.DropDown.new_from_strings(
            theme_names if theme_names else ["No installed SDDM themes found"]
        )
        self.sddm_theme_dropdown.set_sensitive(bool(theme_names))
        theme_card.append(self._setting_field("Theme", self.sddm_theme_dropdown))
        theme_actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.sddm_preview_button = self._button("Preview theme", self.preview_sddm_theme)
        self.sddm_preview_button.set_sensitive(bool(theme_names))
        theme_actions.append(self.sddm_preview_button)
        self.sddm_activate_button = self._button("Activate selected theme", self.apply_sddm_settings)
        self.sddm_activate_button.set_sensitive(bool(theme_names))
        theme_actions.append(self.sddm_activate_button)
        theme_card.append(theme_actions)
        page.append(theme_card)

        appearance_card = self._card(
            "Greeter appearance",
            "Font and cursor values are checked against installed system resources before the privileged helper accepts them.",
        )
        self.sddm_fonts = sddm.available_fonts()
        self.sddm_cursors = sddm.available_cursor_themes()
        self.sddm_font_dropdown = Gtk.DropDown.new_from_strings(
            ["System default", *self.sddm_fonts]
        )
        self.sddm_cursor_dropdown = Gtk.DropDown.new_from_strings(
            ["System default", *self.sddm_cursors]
        )
        self.sddm_cursor_size = Gtk.SpinButton.new_with_range(16, 64, 1)
        self.sddm_cursor_size.set_value(24)
        grid = Gtk.Grid(column_spacing=16, row_spacing=12)
        grid.set_hexpand(True)
        grid.attach(self._setting_field("Font family", self.sddm_font_dropdown), 0, 0, 1, 1)
        grid.attach(self._setting_field("Cursor theme", self.sddm_cursor_dropdown), 1, 0, 1, 1)
        grid.attach(self._setting_field("Cursor size", self.sddm_cursor_size), 0, 1, 1, 1)
        appearance_card.append(grid)
        page.append(appearance_card)

        background_card = self._card(
            "Wallpaper-synchronized greeter",
            "Ouroboros Glass always displays the current desktop wallpaper. A normalized PNG snapshot is refreshed whenever the wallpaper changes, so the greeter does not depend on the data SSD being mounted at boot.",
        )
        background_row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.sddm_background_entry = Gtk.Entry()
        self.sddm_background_entry.set_editable(False)
        self.sddm_background_entry.set_placeholder_text("Wallpaper snapshot is synchronized automatically")
        background_row.append(self.sddm_background_entry)
        self.sddm_background_button = None
        self.sddm_current_wallpaper_button = self._button(
            "Synchronize current desktop wallpaper",
            self.apply_current_wallpaper_to_login_screen,
        )
        background_row.append(self.sddm_current_wallpaper_button)
        self.sddm_background_hint = self._label(
            "The greeter reads /var/lib/sddm/ouroboros/background.png, crest.svg and accent.json. The snapshot is local, boot-safe and independent of the wallpaper volume.",
            css_class="settings-status",
        )
        background_row.append(self.sddm_background_hint)
        background_card.append(background_row)
        page.append(background_card)

        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.sddm_restore_button = self._button("Restore previous settings", self.restore_sddm_settings)
        actions.append(self.sddm_restore_button)
        page.append(actions)

        self.sddm_status = self._label(
            "Preview is non-privileged. Activate the selected theme explicitly; font and cursor changes request administrator authorization. The active login session is never restarted.",
            css_class="settings-status",
        )
        page.append(self.sddm_status)
        self.sddm_theme_dropdown.connect(
            "notify::selected", self._on_sddm_theme_selected
        )
        self.refresh_sddm()
        # Changing the theme dropdown only changes the preview selection.
        # SDDM activation is privileged and must be an explicit user action.
        self.sddm_action_controls = [
            self.sddm_theme_dropdown,
            self.sddm_font_dropdown,
            self.sddm_cursor_dropdown,
            self.sddm_cursor_size,
            self.sddm_activate_button,
            self.sddm_background_button,
            self.sddm_current_wallpaper_button,
            self.sddm_restore_button,
        ]
        self._connect_live_control(self.sddm_font_dropdown, "notify::selected", self._schedule_sddm_apply)
        self._connect_live_control(self.sddm_cursor_dropdown, "notify::selected", self._schedule_sddm_apply)
        self._connect_live_control(self.sddm_cursor_size, "value-changed", self._schedule_sddm_apply)
        return page

    def refresh_sddm(self):
        was_syncing = self._syncing_controls
        self._syncing_controls = True
        try:
            self.sddm_themes = sddm.list_themes()
            current = sddm.current_settings()
            self.sddm_fonts = sddm.available_fonts()
            self.sddm_cursors = sddm.available_cursor_themes()
            if self.sddm_theme_dropdown is not None:
                self.sddm_theme_dropdown.set_model(
                    self.Gtk.StringList.new(
                        [theme.display_name for theme in self.sddm_themes]
                        if self.sddm_themes else ["No installed SDDM themes found"]
                    )
                )
                selected_theme = next(
                    (index for index, theme in enumerate(self.sddm_themes)
                     if theme.name == current.get("Current")),
                    0,
                )
                self.sddm_theme_dropdown.set_selected(selected_theme)
            if self.sddm_font_dropdown is not None:
                self.sddm_font_dropdown.set_model(
                    self.Gtk.StringList.new(["System default", *self.sddm_fonts])
                )
                selected_font = self.sddm_fonts.index(current["Font"]) + 1 if current.get("Font") in self.sddm_fonts else 0
                self.sddm_font_dropdown.set_selected(selected_font)
            if self.sddm_cursor_dropdown is not None:
                self.sddm_cursor_dropdown.set_model(
                    self.Gtk.StringList.new(["System default", *self.sddm_cursors])
                )
                selected_cursor = self.sddm_cursors.index(current["CursorTheme"]) + 1 if current.get("CursorTheme") in self.sddm_cursors else 0
                self.sddm_cursor_dropdown.set_selected(selected_cursor)
            if self.sddm_cursor_size is not None:
                try:
                    size = int(current.get("CursorSize") or 24)
                except ValueError:
                    size = 24
                self.sddm_cursor_size.set_value(max(16, min(64, size)))
            self._on_sddm_theme_selected()
        except (sddm.SDDMSettingsError, OSError, ValueError) as exc:
            if self.sddm_status is not None:
                self.sddm_status.set_text(f"Could not read installed SDDM settings: {exc}")
        finally:
            self._syncing_controls = was_syncing

    def _selected_sddm_theme(self):
        if self.sddm_theme_dropdown is None:
            return None
        selected = self.sddm_theme_dropdown.get_selected()
        if selected >= len(self.sddm_themes):
            return None
        return self.sddm_themes[selected]

    def _on_sddm_theme_selected(self, *_args):
        theme = self._selected_sddm_theme()
        available = bool(theme and theme.name == "ouroboros-glass")
        if self.sddm_current_wallpaper_button is not None:
            self.sddm_current_wallpaper_button.set_sensitive(available)
        if self.sddm_background_hint is not None:
            if theme is None:
                message = "Install Ouroboros Glass to enable automatic wallpaper synchronization."
            elif available:
                message = "The next wallpaper palette update refreshes the local PNG snapshot, crest and accent before the next greeter start."
            else:
                message = f"{theme.display_name} is not the wallpaper-synchronized Ouroboros Glass theme."
            self.sddm_background_hint.set_text(message)

    def apply_current_wallpaper_to_login_screen(self, *_args):
        try:
            preferences = wallpaper_engine.load_preferences()
            current = preferences.get("current", "")
            image = Path(current) if isinstance(current, str) and current else None
            if image is None or image.is_symlink() or not image.is_file():
                raise ValueError("No valid current desktop wallpaper is selected.")
            if not any(theme.name == "ouroboros-glass" for theme in self.sddm_themes):
                raise ValueError("Ouroboros Glass is not installed. Run the unified deployment command first.")
            failures = wallpaper_engine.refresh_current_palette()
            if failures:
                raise ValueError("; ".join(failures[:4]))
            self.sddm_background_entry.set_text(str(image))
            self.sddm_status.set_text(
                "Current wallpaper, Arcana crest, accent and 30 px greeter cursor snapshots are synchronized. They appear at the next greeter start."
            )
        except (wallpaper_engine.WallpaperError, OSError, ValueError) as exc:
            self.sddm_status.set_text(f"Wallpaper synchronization failed: {exc}")

    def choose_sddm_background(self, *_args):
        Gtk = self.Gtk
        dialog = Gtk.FileChooserNative.new(
            "Choose SDDM background",
            self.window,
            Gtk.FileChooserAction.OPEN,
            "Choose",
            "Cancel",
        )
        file_filter = Gtk.FileFilter()
        file_filter.set_name("Images (PNG, JPEG, WebP)")
        for pattern in ("*.png", "*.PNG", "*.jpg", "*.JPG", "*.jpeg", "*.JPEG", "*.webp", "*.WEBP"):
            file_filter.add_pattern(pattern)
        dialog.add_filter(file_filter)

        def selected(native_dialog, response):
            try:
                if response == Gtk.ResponseType.ACCEPT:
                    file = native_dialog.get_file()
                    path = file.get_path() if file is not None else None
                    if path:
                        self.sddm_background_entry.set_text(path)
                        self.apply_sddm_settings()
            finally:
                native_dialog.destroy()

        dialog.connect("response", selected)
        dialog.show()

    def preview_sddm_theme(self, *_args):
        theme = self._selected_sddm_theme()
        if theme is None:
            self.sddm_status.set_text("Choose an installed SDDM theme first.")
            return
        try:
            pid = sddm.preview_theme(theme.name)
            self.sddm_status.set_text(
                f"SDDM test-mode preview launched for {theme.display_name} (process {pid}). Close its preview window when finished; the live greeter is unchanged."
            )
        except (sddm.SDDMSettingsError, OSError, ValueError) as exc:
            self.sddm_status.set_text(f"Could not preview SDDM theme: {exc}")

    def _schedule_sddm_apply(self, *_args):
        """Coalesce rapid font/cursor edits into one authorization request."""
        if self._syncing_controls or self.sddm_busy:
            return
        from gi.repository import GLib

        if self.sddm_apply_source_id:
            GLib.source_remove(self.sddm_apply_source_id)
        self.sddm_apply_source_id = GLib.timeout_add(450, self._apply_sddm_settings_debounced)

    def _apply_sddm_settings_debounced(self):
        self.sddm_apply_source_id = 0
        self.apply_sddm_settings()
        return False

    def _start_sddm_operation(self, operation, success_message: str, after_success=None):
        """Run privileged SDDM work off the GTK thread and return results on the UI loop."""
        if self.sddm_busy:
            return
        from gi.repository import GLib

        if self.sddm_apply_source_id:
            GLib.source_remove(self.sddm_apply_source_id)
            self.sddm_apply_source_id = 0

        previous_sensitivity = []
        for control in self.sddm_action_controls:
            if control is None:
                continue
            previous_sensitivity.append((control, control.get_sensitive()))
            control.set_sensitive(False)

        self.sddm_busy = True
        self.sddm_status.set_text(
            "Waiting for administrator authorization. Settings remains responsive while this operation runs."
        )

        def complete(result: str, error: str):
            self.sddm_busy = False
            for control, was_sensitive in previous_sensitivity:
                control.set_sensitive(was_sensitive)
            if error:
                self.sddm_status.set_text(f"SDDM operation failed: {error}")
            else:
                self.sddm_status.set_text(f"{result} {success_message}")
                if after_success is not None:
                    try:
                        after_success()
                    except Exception as exc:
                        self.sddm_status.set_text(
                            f"SDDM settings were saved, but the page could not refresh: {type(exc).__name__}: {exc}"
                        )
            return False

        def worker():
            try:
                result = operation()
                error = ""
            except Exception as exc:
                result = ""
                error = f"{type(exc).__name__}: {exc}"
            GLib.idle_add(complete, result, error)

        try:
            threading.Thread(
                target=worker,
                name="settings-sddm-authorization",
                daemon=True,
            ).start()
        except (OSError, RuntimeError) as exc:
            complete("", f"Could not start the background operation: {exc}")

    def apply_sddm_settings(self, *_args):
        theme = self._selected_sddm_theme()
        if theme is None:
            self.sddm_status.set_text("No installed SDDM theme is available.")
            return
        font_index = self.sddm_font_dropdown.get_selected()
        cursor_index = self.sddm_cursor_dropdown.get_selected()
        font = self.sddm_fonts[font_index - 1] if 0 < font_index <= len(self.sddm_fonts) else ""
        cursor = self.sddm_cursors[cursor_index - 1] if 0 < cursor_index <= len(self.sddm_cursors) else ""
        payload = {
            "theme": theme.name,
            "font": font,
            "cursor_theme": cursor,
            "cursor_size": self.sddm_cursor_size.get_value_as_int(),
            "background": "",
        }
        self._start_sddm_operation(
            lambda: sddm.apply_settings(payload),
            "Saved immediately; it will appear at the next greeter start. Authentication and session policy were not changed.",
        )

    def restore_sddm_settings(self, *_args):
        def refresh_after_restore():
            self.refresh_sddm()
            self.sddm_background_entry.set_text("")

        self._start_sddm_operation(
            sddm.restore_defaults,
            "Restored; the next greeter start will use these settings. Authentication and session policy were not changed.",
            after_success=refresh_after_restore,
        )

    def _activate_safely(self, _app):
        """Keep the application visible and expose a diagnostic if a page fails to build."""
        try:
            self.activate(_app)
        except Exception as exc:
            detail = traceback.format_exc()
            _report_startup_failure(exc, detail)
            try:
                Gtk = self.Gtk
                if self.window is None:
                    self.window = Gtk.ApplicationWindow(application=self.app)
                self.window.set_title("Settings could not finish loading")
                self.window.set_default_size(620, 260)
                self.window.set_size_request(480, 200)
                content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
                for edge in ("top", "bottom", "start", "end"):
                    getattr(content, f"set_margin_{edge}")(28)
                heading = Gtk.Label(label="Settings encountered a startup error", xalign=0)
                heading.add_css_class("title-2")
                detail_label = Gtk.Label(label=f"{type(exc).__name__}: {exc}", xalign=0, wrap=True)
                detail_label.set_selectable(True)
                content.append(heading)
                content.append(detail_label)
                content.append(Gtk.Label(
                    label="Ouroboros stores this private startup diagnostic in its legacy compatibility path: ~/.local/state/arch-hyprland-desktop/settings-startup.log.",
                    xalign=0, wrap=True,
                ))
                self.window.set_child(content)
                self.window.present()
            except Exception as fallback_exc:
                _report_startup_failure(fallback_exc, traceback.format_exc())

    def activate(self, _app):
        if self.window is not None and self.window.get_visible():
            self.window.present()
            return
        Gtk = self.Gtk
        self.window = Gtk.ApplicationWindow(application=self.app)
        self.window.set_title("Settings")
        self.window.set_default_size(1240, 860)
        self.window.set_size_request(980, 680)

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
        sidebar.set_size_request(252, -1)
        sidebar.set_vexpand(True)
        sidebar.set_margin_top(24)
        sidebar.set_margin_bottom(20)
        sidebar.set_margin_start(14)
        sidebar.set_margin_end(12)

        brand = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        brand.set_margin_start(14)
        brand.set_margin_end(10)
        brand.set_margin_bottom(6)
        brand.append(self._label("SETTINGS", css_class="settings-brand"))
        brand.append(self._label("Ouroboros desktop", css_class="settings-subtitle"))
        sidebar.append(brand)

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(140)
        for spec in navigation.PAGES:
            if spec.key == "appearance":
                child = self._build_appearance_page()
            elif spec.key == "network":
                child = self._build_network_page()
            elif spec.key == "waybar":
                child = self._build_waybar_page()
            elif spec.key == "keybindings":
                child = self._build_keybindings_page()
            elif spec.key == "audio":
                child = self._build_audio_page()
            elif spec.key == "hyprland":
                child = self._build_hyprland_page()
            elif spec.key == "notifications":
                child = self._build_notifications_page()
            elif spec.key == "updates":
                child = self._build_updates_page()
            elif spec.key == "sddm":
                child = self._build_sddm_page()
            else:
                raise RuntimeError(f"No Settings page builder is registered for {spec.key!r}.")
            self.stack.add_titled(child, spec.key, spec.title)
        self.stack.set_visible_child_name(self.initial_page)

        stack_sidebar = Gtk.StackSidebar()
        stack_sidebar.set_stack(self.stack)
        stack_sidebar.set_hexpand(True)
        stack_sidebar.set_vexpand(True)
        sidebar.append(stack_sidebar)

        main = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        main.set_hexpand(True)
        main.set_vexpand(True)
        scroll = Gtk.ScrolledWindow()
        scroll.add_css_class("settings-scroll")
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_overlay_scrolling(False)
        scroll.set_child(self.stack)
        scroll.set_hexpand(True)
        scroll.set_vexpand(True)
        self.stack.set_hexpand(True)
        self.stack.set_vexpand(True)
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
        if self.output_dropdown is not None:
            self._connect_live_control(self.output_dropdown, "notify::selected", self.apply_output)
        if self.input_dropdown is not None:
            self._connect_live_control(self.input_dropdown, "notify::selected", self.apply_input)
        self.refresh_network()
        portal = appearance.get_portal_color_scheme()
        mode, mode_error = _safe_appearance_mode()
        if mode_error:
            self.appearance_load_error = mode_error
        self._update_status(
            f"Appearance: {mode}. XDG portal color-scheme: {portal if portal is not None else 'not readable'}."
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

    def _update_cursor_style_preview(self, style: str) -> None:
        """Preview the selected immutable pointer artwork at a larger size."""
        picture = self.cursor_style_preview
        if picture is None:
            return
        source_name = brand_cursor.POINTER_STYLE_SOURCES.get(style)
        if source_name is None:
            picture.set_paintable(None)
            return
        try:
            for theme in brand_cursor._theme_roots(Path.home()):
                candidate = theme / "templates" / "source" / f"{source_name}.svg"
                if candidate.is_file() and not candidate.is_symlink():
                    picture.set_filename(str(candidate))
                    return
        except (brand_cursor.CursorPaletteError, OSError):
            pass
        picture.set_paintable(None)

    def apply_cursor_style(self, *_args):
        if self.cursor_style_dropdown is None:
            return
        styles = tuple(brand_cursor.POINTER_STYLE_OPTIONS)
        selected = self.cursor_style_dropdown.get_selected()
        if selected < 0 or selected >= len(styles):
            return
        style = styles[selected]
        if style == self.cursor_style_selected:
            return
        previous = self.cursor_style_selected
        try:
            brand_cursor.set_pointer_style(style)
            self.cursor_style_selected = style
            self._update_cursor_style_preview(style)
            label = brand_cursor.POINTER_STYLE_OPTIONS[style]
            self._update_status(
                f"Mouse pointer changed to {label} at 30 px (60 px high-DPI assets also updated)."
            )
        except (brand_cursor.CursorPaletteError, OSError, ValueError) as exc:
            self.cursor_style_dropdown.set_selected(styles.index(previous))
            self._update_cursor_style_preview(previous)
            self._update_status(f"Mouse pointer change failed; the previous cursor was restored: {exc}")

    def refresh_audio(self):
        old_output = self._selected_audio_device("output")
        old_input = self._selected_audio_device("input")
        try:
            self.output_devices = audio.list_devices("output")
            self.input_devices = audio.list_devices("input")
            self._fill_dropdown(self.output_dropdown, self.output_devices, preferred_device=old_output)
            self._fill_dropdown(self.input_dropdown, self.input_devices, preferred_device=old_input)
        except (audio.AudioControlError, ValueError) as exc:
            self.output_devices = []
            self.input_devices = []
            self._fill_dropdown(self.output_dropdown, [])
            self._fill_dropdown(self.input_dropdown, [])
            self._update_status(f"Audio endpoint listing unavailable: {exc}")

        try:
            self.audio_hardware_devices = audio.list_hardware_devices()
            self._populate_audio_hardware()
            self._update_status("Audio devices refreshed.")
        except (audio.AudioControlError, ValueError) as exc:
            self.audio_hardware_devices = []
            self._populate_audio_hardware()
            self._update_status(f"Audio hardware profiles unavailable: {exc}")

    def _populate_audio_hardware(self):
        box = self.audio_hardware_box
        if box is None:
            return
        child = box.get_first_child()
        while child is not None:
            following = child.get_next_sibling()
            box.remove(child)
            child = following

        if not self.audio_hardware_devices:
            box.append(self._label("No audio hardware devices were found."))
            return

        try:
            preferred_profiles = audio.load_preferred_audio_profiles()
        except audio.AudioControlError as exc:
            preferred_profiles = {}
            self._update_status(f"Saved audio profiles unavailable: {exc}")

        Gtk = self.Gtk
        for device in self.audio_hardware_devices:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            card.set_hexpand(True)
            card.add_css_class("settings-card")

            title = self._label(device.display_name, True)
            card.append(title)

            header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            state = self._label(
                "Enabled" if device.is_enabled else "Disabled",
                css_class="settings-status",
            )
            state.set_hexpand(False)
            toggle = Gtk.Switch()
            toggle.set_valign(Gtk.Align.CENTER)
            toggle.set_active(device.is_enabled)
            header.append(state)
            header.append(toggle)
            card.append(header)

            if device.hardware_description != device.display_name:
                card.append(self._label(f"Hardware: {device.hardware_description}",
                                        css_class="settings-subtitle"))

            active_profile = device.active_profile
            current_name = active_profile.name if active_profile else "Unknown"
            card.append(self._label(
                f"Current profile: {current_name}",
                css_class="settings-subtitle",
            ))

            choices = [
                profile for profile in device.profiles
                if profile.index != 0
                and (profile.availability != "unavailable" or profile.is_active)
            ]
            choice_labels = [
                profile.name
                + (" · Availability unknown" if profile.availability == "unknown" else "")
                for profile in choices
            ]
            profile_dropdown = Gtk.DropDown.new_from_strings(
                choice_labels if choice_labels else ["No selectable profile"]
            )
            profile_dropdown.set_hexpand(True)
            profile_dropdown.set_sensitive(bool(choices))

            selected_profile = (
                active_profile.index if active_profile and active_profile.index != 0
                else preferred_profiles.get(device.name)
            )
            selected_index = next(
                (index for index, profile in enumerate(choices)
                 if profile.index == selected_profile),
                next(
                    (index for index, profile in enumerate(choices)
                     if profile.availability == "available"),
                    0,
                ),
            )
            if choices:
                profile_dropdown.set_selected(selected_index)

            profile_controls = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            profile_controls.append(self._label("Profile"))
            profile_dropdown.set_hexpand(True)
            profile_controls.append(profile_dropdown)
            card.append(profile_controls)

            toggle.set_sensitive(bool(choices))
            toggle.connect(
                "notify::active",
                lambda widget, _pspec, item=device, dropdown=profile_dropdown,
                       options=choices: self._on_audio_device_toggle(
                           widget, item, dropdown, options
                       ),
            )
            profile_dropdown.connect(
                "notify::selected",
                lambda widget, _pspec, item=device, switch=toggle,
                       options=choices: self._on_audio_profile_selected(
                           widget, item, switch, options
                       ),
            )
            box.append(card)

    def _on_audio_device_toggle(self, toggle, device, profile_dropdown, choices):
        enabled = toggle.get_active()
        if enabled:
            selected = profile_dropdown.get_selected()
            if selected >= len(choices):
                toggle.set_active(False)
                self._update_status("Choose an available profile before enabling this device.")
                return
            profile_index = choices[selected].index
        else:
            profile_index = 0
        try:
            audio.set_device_profile(
                device.object_id,
                profile_index,
                expected_name=device.name,
            )
            self._update_status(
                f"{device.display_name}: {'enabled' if enabled else 'disabled'}."
            )
        except (audio.AudioControlError, ValueError) as exc:
            self._update_status(f"Could not change {device.display_name}: {exc}")
        self.refresh_audio()

    def _on_audio_profile_selected(self, dropdown, device, toggle, choices):
        selected = dropdown.get_selected()
        if selected >= len(choices):
            return
        profile = choices[selected]
        try:
            if toggle.get_active():
                audio.set_device_profile(
                    device.object_id,
                    profile.index,
                    expected_name=device.name,
                )
                self._update_status(f"{device.display_name}: {profile.name}.")
                self.refresh_audio()
            else:
                audio.remember_audio_profile(device.name, profile.index)
                self._update_status(
                    f"Preferred profile saved for {device.display_name}: {profile.name}."
                )
        except (audio.AudioControlError, ValueError) as exc:
            self._update_status(f"Could not change {device.display_name}: {exc}")
            self.refresh_audio()

    def _dropdown_for_kind(self, kind):
        return self.output_dropdown if kind == "output" else self.input_dropdown

    def _devices_for_kind(self, kind):
        return self.output_devices if kind == "output" else self.input_devices

    def _selected_audio_device(self, kind):
        dropdown = self._dropdown_for_kind(kind)
        devices = self._devices_for_kind(kind)
        if dropdown is None:
            return None
        selected = dropdown.get_selected()
        if selected >= len(devices):
            return None
        return devices[selected]

    def _fill_dropdown(self, dropdown, devices, preferred_device=None):
        if dropdown is None:
            return
        Gtk = self.Gtk
        was_syncing = self._syncing_controls
        self._syncing_controls = True
        try:
            if not devices:
                dropdown.set_model(Gtk.StringList.new(["No device available"]))
                dropdown.set_selected(0)
                return
            labels = [audio.display_device_name(device) for device in devices]
            dropdown.set_model(Gtk.StringList.new(labels))
            selected = next(
                (index for index, device in enumerate(devices)
                 if preferred_device is not None and device.name == preferred_device.name),
                next((index for index, device in enumerate(devices) if device.is_default), 0),
            )
            dropdown.set_selected(selected)
        finally:
            self._syncing_controls = was_syncing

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
            self._update_status(f"Default {kind} changed to {audio.display_device_name(device)}.")
            self.refresh_audio()
        except (audio.AudioControlError, ValueError) as exc:
            self._update_status(f"Could not change {kind}: {exc}")
            self.refresh_audio()
    def run(self, argv=None):
        return self.app.run(argv if argv is not None else [sys.argv[0]])


def main() -> int:
    parser = argparse.ArgumentParser(description="Ouroboros desktop Settings")
    parser.add_argument(
        "--page",
        choices=tuple(spec.key for spec in navigation.PAGES),
        default="appearance",
        help="Open Settings on a specific page.",
    )
    args = parser.parse_args()
    try:
        app = SettingsApplication(initial_page=args.page)
        return app.run([sys.argv[0]])
    except Exception as exc:
        _report_startup_failure(exc, traceback.format_exc())
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
