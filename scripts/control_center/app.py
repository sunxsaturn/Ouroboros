#!/usr/bin/env python3
"""GTK4 read-only Control Center for Arch Hyprland Desktop."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from control_center.system_manager import ReadOnlyError, StatusItem, collect_snapshot  # noqa: E402


CSS = b"""
window, .app-shell { background: #0b0e16; color: #edf1fb; }
headerbar { background: #101625; color: #edf1fb; border-bottom: 1px solid #29334c; }
.app-title { color: #f5f7ff; font-size: 1.35em; font-weight: 700; }
.app-subtitle { color: #a8b4ce; font-size: 0.9em; }
.sidebar { background: #101625; padding: 8px; }
.sidebar row { border: 2px solid transparent; border-radius: 8px; padding: 10px 8px; }
.sidebar row:selected { background: #272b50; color: #ffffff; }
.sidebar row:focus { border-color: #aebaff; }
.page { padding: 24px; }
.page-title { color: #f4f6ff; font-size: 1.8em; font-weight: 700; }
.page-description { color: #a8b4ce; font-size: 0.975em; }
.status-card { background: #151c2b; border: 1px solid #28344e; border-radius: 12px; padding: 16px; }
.status-name { color: #aebbd5; font-size: 0.9em; }
.status-value { color: #edf1fb; font-size: 1.35em; font-weight: 650; }
.status-detail { color: #94a4c2; font-size: 0.825em; }
.state-good { color: #66d9a6; }
.state-warning { color: #ff7188; }
.state-unknown { color: #a8b4ce; }
.notice { background: #171d35; border: 1px solid #343b70; border-radius: 10px; padding: 14px; color: #c7d0f4; }
.refresh-button { background: #30386f; color: #ffffff; border: 2px solid transparent; border-radius: 8px; }
.refresh-button:hover { background: #414c91; }
.refresh-button:focus { border-color: #aebaff; }
"""

# System preference media queries are supported by GTK 4.20 and newer.
# Older GTK 4 releases keep the default dark appearance and scalable type.
CSS_PREFERENCES = b"""
@media (prefers-color-scheme: light) {
  window, .app-shell { background: #f4f6fb; color: #182238; }
  headerbar, .sidebar { background: #e8edf6; color: #182238; }
  headerbar { border-bottom-color: #c4cede; }
  .app-title, .page-title, .status-value { color: #182238; }
  .app-subtitle, .page-description { color: #40506b; }
  .sidebar row:selected { background: #d8e1f6; color: #17264c; }
  .sidebar row:focus { border-color: #233fbd; }
  .status-card { background: #ffffff; border-color: #c1cada; }
  .status-name { color: #35445d; }
  .status-detail { color: #42516a; }
  .state-good { color: #087447; }
  .state-warning { color: #a51e43; }
  .state-unknown { color: #34425c; }
  .notice { background: #e4eafa; border-color: #8798c2; color: #1e2e54; }
  .refresh-button { background: #354b99; color: #ffffff; }
  .refresh-button:hover { background: #263d86; }
  .refresh-button:focus { border-color: #233fbd; }
}

@media (prefers-contrast: more) {
  .page-description, .status-name, .status-detail { color: #f8faff; }
  .status-card { border: 2px solid #f8faff; }
  .sidebar row { border-color: #f8faff; }
  .refresh-button { border-color: #f8faff; }
  .sidebar row:focus, .refresh-button:focus { border: 4px solid #ffffff; }
}

@media (prefers-contrast: more) and (prefers-color-scheme: light) {
  .page-description, .status-name, .status-detail { color: #172238; }
  .status-card { border: 2px solid #172238; }
  .sidebar row { border-color: #172238; }
  .refresh-button { border-color: #172238; }
  .sidebar row:focus, .refresh-button:focus { border: 4px solid #233fbd; }
}
"""


PAGES = (
    ("overview", "Overview", "The current workstation at a glance.", "Overview"),
    ("desktop", "Desktop", "Hyprland and connected display information.", "Desktop"),
    ("hardware", "Hardware", "Read-only audio subsystem status.", "Hardware"),
    ("manager", "System Manager", "Service and package status without privileged actions.", "System Manager"),
    ("recovery", "Recovery", "Read-only restore-journal visibility.", "Recovery"),
)


def _gtk_modules():
    try:
        import gi
        gi.require_version("Gtk", "4.0")
        from gi.repository import Gdk, Gio, Gtk
    except (ImportError, ValueError) as exc:
        raise RuntimeError("GTK4 and python-gobject are required to open the graphical Control Center.") from exc
    return Gdk, Gio, Gtk


def _stylesheet_for_gtk(Gtk) -> bytes:
    """Keep preference media queries gated to the GTK version that supports them."""
    try:
        supports_preferences = Gtk.get_major_version() > 4 or (
            Gtk.get_major_version() == 4 and Gtk.get_minor_version() >= 20
        )
    except AttributeError:
        supports_preferences = False
    return CSS + CSS_PREFERENCES if supports_preferences else CSS


def _load_stylesheet(provider, stylesheet: bytes):
    """Use the non-deprecated GTK API where available, with a GTK 4.0 fallback."""
    load_from_string = getattr(provider, "load_from_string", None)
    if load_from_string is not None:
        load_from_string(stylesheet.decode("utf-8"))
    else:
        provider.load_from_data(stylesheet)


def _apply_system_preferences(Gtk, provider, settings=None, listen_for_changes=True):
    """Bridge GTK's desktop preferences into this app's CSS media-query provider."""
    try:
        supported = Gtk.get_major_version() > 4 or (
            Gtk.get_major_version() == 4 and Gtk.get_minor_version() >= 20
        )
    except AttributeError:
        supported = False
    if not supported:
        return None

    # Keep the established dark appearance when the desktop has no preference
    # portal or reports an unsupported/default color scheme.
    provider.set_property(
        "prefers-color-scheme", Gtk.InterfaceColorScheme.DARK
    )
    provider.set_property(
        "prefers-contrast", Gtk.InterfaceContrast.NO_PREFERENCE
    )

    settings = settings or Gtk.Settings.get_default()
    if settings is None:
        return None

    def update_preferences(*_args):
        system_scheme = settings.get_property("gtk-interface-color-scheme")
        scheme = (
            Gtk.InterfaceColorScheme.LIGHT
            if system_scheme == Gtk.InterfaceColorScheme.LIGHT
            else Gtk.InterfaceColorScheme.DARK
        )
        system_contrast = settings.get_property("gtk-interface-contrast")
        contrast = (
            Gtk.InterfaceContrast.MORE
            if system_contrast == Gtk.InterfaceContrast.MORE
            else Gtk.InterfaceContrast.NO_PREFERENCE
        )
        provider.set_property("prefers-color-scheme", scheme)
        provider.set_property("prefers-contrast", contrast)

    update_preferences()
    if listen_for_changes:
        settings.connect(
            "notify::gtk-interface-color-scheme", update_preferences
        )
        settings.connect(
            "notify::gtk-interface-contrast", update_preferences
        )
    return settings


def _apply_preview_theme(
    Gtk,
    provider,
    preview_light: bool = False,
    preview_high_contrast: bool = False,
):
    """Apply isolated theme previews without changing desktop settings."""
    if not (preview_light or preview_high_contrast):
        return
    try:
        supported = Gtk.get_major_version() > 4 or (
            Gtk.get_major_version() == 4 and Gtk.get_minor_version() >= 20
        )
    except AttributeError:
        supported = False
    if not supported:
        raise RuntimeError("Theme previews require GTK 4.20 or newer.")
    if preview_light:
        provider.set_property(
            "prefers-color-scheme", Gtk.InterfaceColorScheme.LIGHT
        )
    if preview_high_contrast:
        provider.set_property(
            "prefers-contrast", Gtk.InterfaceContrast.MORE
        )


def _update_accessible_properties(widget, Gtk, properties: dict[str, object]) -> bool:
    """Apply GTK accessible metadata when the binding exposes the property API."""
    updater = getattr(widget, "update_property", None)
    accessible_properties = getattr(Gtk, "AccessibleProperty", None)
    if updater is None or accessible_properties is None:
        return False

    names = []
    values = []
    for name, value in properties.items():
        prop = getattr(accessible_properties, name, None)
        if prop is None:
            continue
        names.append(prop)
        values.append(value)

    if not names:
        return False
    updater(names, values)
    return True


def _announce_accessible(widget, Gtk, message: str) -> bool:
    """Send a non-interrupting screen-reader announcement on GTK 4.14+."""
    try:
        supported = Gtk.get_major_version() > 4 or (
            Gtk.get_major_version() == 4 and Gtk.get_minor_version() >= 14
        )
    except AttributeError:
        supported = False
    if not supported:
        return False

    announce = getattr(widget, "announce", None)
    priorities = getattr(Gtk, "AccessibleAnnouncementPriority", None)
    medium = getattr(priorities, "MEDIUM", None)
    if announce is None or medium is None:
        return False
    announce(message, medium)
    return True


def _card(Gtk, item: StatusItem):
    card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    card.add_css_class("status-card")
    name = Gtk.Label(label=item.name, xalign=0)
    name.add_css_class("status-name")
    value = Gtk.Label(label=item.value, xalign=0, wrap=True)
    value.add_css_class("status-value")
    value.set_selectable(True)
    state_class = f"state-{item.state}" if item.state in {"good", "warning", "unknown"} else "state-unknown"
    value.add_css_class(state_class)
    detail = Gtk.Label(label=item.detail, xalign=0, wrap=True)
    detail.add_css_class("status-detail")
    card.append(name)
    card.append(value)
    card.append(detail)
    return card


def _page(Gtk, title: str, description: str, items: tuple[StatusItem, ...]):
    page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
    page.add_css_class("page")
    heading = Gtk.Label(label=title, xalign=0)
    heading.add_css_class("page-title")
    page.append(heading)
    subtitle = Gtk.Label(label=description, xalign=0, wrap=True)
    subtitle.add_css_class("page-description")
    page.append(subtitle)

    cards = Gtk.FlowBox()
    cards.add_css_class("status-grid")
    cards.set_selection_mode(Gtk.SelectionMode.NONE)
    cards.set_homogeneous(True)
    cards.set_min_children_per_line(1)
    cards.set_max_children_per_line(2)
    cards.set_row_spacing(12)
    cards.set_column_spacing(12)
    for item in items:
        cards.append(_card(Gtk, item))
    page.append(cards)
    return page


class ControlCenterApplication:
    """Create the GTK application lazily so CLI checks do not need a display."""

    def __init__(
        self,
        preview_light: bool = False,
        preview_high_contrast: bool = False,
    ):
        self.preview_light = preview_light
        self.preview_high_contrast = preview_high_contrast
        self.Gdk, self.Gio, self.Gtk = _gtk_modules()
        self.application = self.Gtk.Application(
            application_id="org.archhyprland.ControlCenter",
            flags=self.Gio.ApplicationFlags.DEFAULT_FLAGS,
        )
        self.snapshot = collect_snapshot()
        self.stack = None
        self.pages = {}
        self.window = None
        self._css_provider = None
        self._css_preferences_settings = None
        self.application.connect("activate", self._activate)
        self._install_keyboard_actions()

    def _install_keyboard_actions(self):
        """Register fixed app actions and their documented desktop accelerators."""
        refresh = self.Gio.SimpleAction.new("refresh-status", None)
        refresh.connect("activate", self._refresh_action)
        self.application.add_action(refresh)
        self.application.set_accels_for_action("app.refresh-status", ["<Primary>r"])

        for index, (page_id, _title, _description, _group) in enumerate(PAGES, start=1):
            action_name = f"show-{page_id}"
            action = self.Gio.SimpleAction.new(action_name, None)
            action.connect("activate", self._page_action(page_id))
            self.application.add_action(action)
            self.application.set_accels_for_action(
                f"app.{action_name}", [f"<Primary>{index}"]
            )

    def _refresh_action(self, _action, _parameter):
        self._refresh(None)

    def _page_action(self, page_id: str):
        def activate(_action, _parameter):
            if self.stack is not None and page_id in self.pages:
                self.stack.set_visible_child_name(page_id)
        return activate

    def _activate(self, application):
        Gtk = self.Gtk
        self.window = Gtk.ApplicationWindow(application=application)
        self.window.set_title("Arch Hyprland Control Center")
        self.window.set_default_size(1040, 720)

        display = self.Gdk.Display.get_default()
        if display is not None:
            provider = Gtk.CssProvider()
            _load_stylesheet(provider, _stylesheet_for_gtk(Gtk))
            self._css_provider = provider
            self._css_preferences_settings = _apply_system_preferences(
                Gtk,
                provider,
                listen_for_changes=not (
                    self.preview_light or self.preview_high_contrast
                ),
            )
            _apply_preview_theme(
                Gtk,
                provider,
                preview_light=self.preview_light,
                preview_high_contrast=self.preview_high_contrast,
            )
            Gtk.StyleContext.add_provider_for_display(
                display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )

        shell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        shell.add_css_class("app-shell")
        header = Gtk.HeaderBar()
        title = Gtk.Label(label="Arch Hyprland Control Center")
        title.add_css_class("app-title")
        shortcut_hint = Gtk.Label(label="Ctrl+1–5: switch pages  ·  Ctrl+R: refresh")
        shortcut_hint.add_css_class("app-subtitle")
        title_area = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        title_area.append(title)
        title_area.append(shortcut_hint)
        header.set_title_widget(title_area)
        refresh = Gtk.Button(label="Refresh status")
        refresh.set_focusable(True)
        refresh.add_css_class("refresh-button")
        refresh.set_tooltip_text("Refresh all read-only workstation status checks (Ctrl+R)")
        _update_accessible_properties(
            refresh,
            Gtk,
            {"KEY_SHORTCUTS": "Control+R"},
        )
        refresh.connect("clicked", self._refresh)
        header.pack_end(refresh)
        shell.append(header)

        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_hexpand(True)
        self.stack.set_vexpand(True)
        self._populate_pages()
        sidebar = Gtk.StackSidebar()
        sidebar.add_css_class("sidebar")
        sidebar.set_stack(self.stack)
        sidebar_scroll = Gtk.ScrolledWindow()
        sidebar_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sidebar_scroll.set_min_content_width(156)
        sidebar_scroll.set_max_content_width(216)
        sidebar_scroll.set_child(sidebar)
        sidebar_scroll.set_vexpand(True)
        body.append(sidebar_scroll)
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_child(self.stack)
        scroller.set_hexpand(True)
        scroller.set_vexpand(True)
        body.append(scroller)
        shell.append(body)
        self.window.set_child(shell)
        self.window.present()

    def _build_page(self, page_id: str, title: str, description: str, group: str):
        page = _page(self.Gtk, title, description, self.snapshot.for_group(group))
        if page_id == "manager":
            notice = self.Gtk.Label(
                label=(
                    "Read-only mode: package installation, upgrades, service changes, "
                    "mount operations and privileged actions are intentionally unavailable "
                    "until their approval and recovery boundaries are implemented."
                ),
                xalign=0,
                wrap=True,
            )
            notice.add_css_class("notice")
            page.append(notice)
        return page

    def _populate_pages(self):
        for page_id, title, description, group in PAGES:
            page = self._build_page(page_id, title, description, group)
            self.stack.add_titled(page, page_id, title)
            self.pages[page_id] = page

    def _refresh(self, _button):
        try:
            visible_page = self.stack.get_visible_child_name()
            self.snapshot = collect_snapshot()
            for page_id, title, description, group in PAGES:
                old_page = self.pages[page_id]
                new_page = self._build_page(page_id, title, description, group)
                self.stack.remove(old_page)
                self.stack.add_titled(new_page, page_id, title)
                self.pages[page_id] = new_page
            if visible_page in self.pages:
                self.stack.set_visible_child_name(visible_page)
            _announce_accessible(
                getattr(self, "window", None),
                self.Gtk,
                f"Status refresh complete. {len(self.snapshot.items)} status items updated.",
            )
        except ReadOnlyError as exc:
            print(str(exc), file=sys.stderr)
            _announce_accessible(
                getattr(self, "window", None),
                self.Gtk,
                "Status refresh failed. Existing status information may be out of date.",
            )

    def run(self, argv: list[str]) -> int:
        return self.application.run(argv)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="show the read-only launch plan")
    mode.add_argument("--check", action="store_true", help="collect status without opening a window")
    mode.add_argument("--preview-light", action="store_true", help="temporarily preview the light palette without changing system settings")
    mode.add_argument("--preview-high-contrast", action="store_true", help="temporarily preview high contrast in the default dark palette")
    mode.add_argument("--preview-light-high-contrast", action="store_true", help="temporarily preview the light palette with increased contrast")
    args = parser.parse_args(argv)

    try:
        if args.dry_run:
            print("PLAN ONLY — the Control Center will display local status using fixed read-only probes.")
            print("No package, service, mount, boot, wallpaper, configuration or privileged action is performed.")
            return 0
        if args.check:
            snapshot = collect_snapshot()
            print(f"PASS: collected {len(snapshot.items)} read-only status items.")
            print("No state-changing operation is available in this alpha.")
            return 0
        if (
            args.preview_light
            or args.preview_high_contrast
            or args.preview_light_high_contrast
        ):
            application = ControlCenterApplication(
                preview_light=(
                    args.preview_light or args.preview_light_high_contrast
                ),
                preview_high_contrast=(
                    args.preview_high_contrast
                    or args.preview_light_high_contrast
                ),
            )
            return application.run([sys.argv[0]])
        application = ControlCenterApplication()
        return application.run(sys.argv if argv is None else [sys.argv[0], *argv])
    except (ReadOnlyError, RuntimeError) as exc:
        print(f"CONTROL CENTER UNAVAILABLE: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
