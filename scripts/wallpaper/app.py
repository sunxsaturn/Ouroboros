#!/usr/bin/env python3
"""Ouroboros GTK4 Wallpapers app with local previews and a stable desktop palette."""
from __future__ import annotations
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from wallpaper import engine, session  # noqa: E402


def _gtk():
    try:
        import gi
        gi.require_version("Gtk", "4.0")
        gi.require_version("Gdk", "4.0")
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import Gio, GLib, Gdk, GdkPixbuf, Gtk
    except (ImportError, ValueError) as exc:
        raise RuntimeError("GTK4, GdkPixbuf and python-gobject are required for Wallpaper.") from exc
    return Gio, GLib, Gdk, GdkPixbuf, Gtk


class WallpaperApplication:
    PREVIEW_PAGE_SIZE = 24

    def __init__(self):
        self.Gio, self.GLib, self.Gdk, self.GdkPixbuf, self.Gtk = _gtk()
        self.app = self.Gtk.Application(
            application_id="org.archhyprland.Wallpaper",
            flags=self.Gio.ApplicationFlags.DEFAULT_FLAGS,
        )
        self.prefs = engine.load_preferences()
        self.window = self.chooser = None
        self.images = []
        self.preview_page = 0
        self.folder_label = self.count_label = None
        self.preview_picture = self.preview_caption = self.palette_label = None
        self.schedule_label = self.status = None
        self.interval = self.custom = self.order = self.toggle = None
        self.gallery = self.gallery_page_label = None
        self.gallery_previous = self.gallery_next = self.live_check_label = None
        self.css_provider = None
        self.palette_monitor = None
        self.theme_settings = None
        self.app.connect("activate", self.activate)

    def label(self, text, title=False):
        widget = self.Gtk.Label(label=text, xalign=0, wrap=True)
        if title:
            widget.add_css_class("title-2")
        return widget

    def button(self, text, callback):
        widget = self.Gtk.Button(label=text)
        widget.connect("clicked", callback)
        widget.set_halign(self.Gtk.Align.START)
        return widget

    def section(self, title, description=None):
        card = self.Gtk.Box(orientation=self.Gtk.Orientation.VERTICAL, spacing=11)
        card.add_css_class("wallpaper-card")
        heading = self.label(title)
        heading.add_css_class("wallpaper-section-title")
        card.append(heading)
        if description:
            detail = self.label(description)
            detail.add_css_class("wallpaper-muted")
            card.append(detail)
        return card

    def install_visual_identity(self):
        display = self.Gdk.Display.get_default()
        if display is None:
            return
        self.css_provider = self.Gtk.CssProvider()
        self.Gtk.StyleContext.add_provider_for_display(
            display,
            self.css_provider,
            self.Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )
        self.install_global_theme_monitor()
        self.apply_accent_css()

    def install_global_theme_monitor(self):
        try:
            self.theme_settings = self.Gio.Settings.new("org.gnome.desktop.interface")
            self.theme_settings.connect("changed::color-scheme", self.global_theme_changed)
            self.theme_settings.connect("changed::gtk-theme", self.global_theme_changed)
        except Exception:
            self.theme_settings = None

    def global_theme_changed(self, *_args):
        self.GLib.idle_add(self.refresh_global_theme)

    def refresh_global_theme(self):
        self.apply_accent_css()
        return False

    def apply_accent_css(self):
        if self.css_provider is None:
            return
        try:
            palette = engine.load_palette()
        except engine.WallpaperError:
            palette = None
        try:
            mode = engine.appearance.get_effective_palette_mode()
        except Exception:
            mode = str(palette.get("mode", "dark")) if palette else "dark"
        if mode not in {"light", "dark"}:
            mode = "dark"
        if mode == "dark":
            window_background = "#090c14"
            card_background = "#121826"
            hero_background = "#0f1520"
            text_color = "#f4f6fb"
            muted_color = "#aab3c3"
            border_color = "#273143"
        else:
            window_background = "#f5f7fb"
            card_background = "#ffffff"
            hero_background = "#eef2f8"
            text_color = "#202738"
            muted_color = "#626d7f"
            border_color = "#dde3ec"
        accent = palette.get("accent") if palette else None
        foreground = palette.get("accent_foreground") if palette else None
        if not isinstance(accent, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", accent):
            accent = "#ffffff" if mode == "dark" else "#56647a"
        if not isinstance(foreground, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", foreground):
            foreground = "#111722" if mode == "dark" else "#ffffff"
        css = f"""
@define-color wallpaper_accent {accent};
@define-color wallpaper_accent_foreground {foreground};
@define-color wallpaper_window_background {window_background};
@define-color wallpaper_card_background {card_background};
@define-color wallpaper_hero_background {hero_background};
@define-color wallpaper_text {text_color};
@define-color wallpaper_muted {muted_color};
@define-color wallpaper_border {border_color};
window.wallpaper-studio {{
  background-color: @wallpaper_window_background;
  color: @wallpaper_text;
}}
.wallpaper-root {{
  padding: 22px;
}}
.wallpaper-hero {{
  padding: 25px;
  border-radius: 20px;
  background-color: @wallpaper_hero_background;
  border: 1px solid @wallpaper_border;
}}
.wallpaper-kicker {{
  color: @wallpaper_accent;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 1.5px;
}}
.wallpaper-hero-title {{
  font-size: 30px;
  font-weight: 700;
}}
.wallpaper-section-title {{
  font-size: 17px;
  font-weight: 700;
}}
.wallpaper-muted {{
  color: @wallpaper_muted;
}}
.wallpaper-card {{
  padding: 18px;
  border-radius: 18px;
  background-color: @wallpaper_card_background;
  border: 1px solid @wallpaper_border;
  color: @wallpaper_text;
}}
.wallpaper-preview {{
  border-radius: 14px;
  background-color: @wallpaper_hero_background;
}}
button.wallpaper-thumbnail {{
  padding: 8px;
  border-radius: 12px;
  border: 1px solid @wallpaper_border;
  background-color: @wallpaper_card_background;
}}
button.wallpaper-thumbnail:hover {{
  border-color: @wallpaper_accent;
}}
button.wallpaper-thumbnail.current {{
  border: 2px solid @wallpaper_accent;
}}
button.wallpaper-primary {{
  padding: 9px 18px;
  border-radius: 11px;
  background-color: @wallpaper_accent;
  color: @wallpaper_accent_foreground;
  font-weight: 700;
}}
.wallpaper-status {{
  padding: 12px;
  border-radius: 11px;
  background-color: alpha(@wallpaper_accent, 0.14);
}}
"""
        self.css_provider.load_from_data(css.encode("utf-8"))

    def ensure_palette_monitor(self):
        if self.palette_monitor is not None:
            return
        try:
            palette_path = Path(engine.palette_path())
            if not palette_path.parent.is_dir():
                return
            directory = self.Gio.File.new_for_path(str(palette_path.parent))
            self.palette_monitor = directory.monitor_directory(
                self.Gio.FileMonitorFlags.NONE, None
            )
            self.palette_monitor.connect("changed", self.palette_file_changed)
        except Exception:
            self.palette_monitor = None

    def palette_file_changed(self, _monitor, file, other_file, _event):
        palette_name = Path(engine.palette_path()).name
        if not any(
            candidate is not None and candidate.get_basename() == palette_name
            for candidate in (file, other_file)
        ):
            return
        self.GLib.idle_add(self.reload_external_wallpaper_state)

    def reload_external_wallpaper_state(self):
        try:
            self.prefs = engine.load_preferences()
            self.apply_accent_css()
            self.refresh()
        except (engine.WallpaperError, OSError) as exc:
            self.status_text(f"Wallpaper state changed but could not be refreshed: {exc}")
        return False

    def status_text(self, text):
        if self.status is not None:
            self.status.set_text(text)

    def activate(self, _app):
        if self.window is not None and self.window.get_visible():
            self.window.present()
            return
        Gtk = self.Gtk
        self.window = Gtk.ApplicationWindow(application=self.app)
        self.window.set_title("Wallpapers")
        self.window.set_default_size(1080, 920)
        self.window.set_size_request(720, 640)
        self.window.add_css_class("wallpaper-studio")
        self.install_visual_identity()

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        root.add_css_class("wallpaper-root")

        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        hero.add_css_class("wallpaper-hero")
        kicker = self.label("WALLPAPERS")
        kicker.add_css_class("wallpaper-kicker")
        hero.append(kicker)
        heading = self.label("Wallpapers")
        heading.add_css_class("wallpaper-hero-title")
        hero.append(heading)
        tagline = self.label(
            "Your collection, your rhythm. Choose a local folder, preview every image, "
            "while keeping the saved desktop appearance unchanged."
        )
        tagline.add_css_class("wallpaper-muted")
        hero.append(tagline)
        root.append(hero)

        source = self.section(
            "Your collection",
            "Choose a folder on a local drive. Images stay where they are; nothing is downloaded or moved.",
        )
        self.folder_label = self.label("No folder selected")
        self.folder_label.set_selectable(True)
        source.append(self.folder_label)
        folder_actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        folder_actions.append(self.button("Choose folder…", self.choose_folder))
        folder_actions.append(self.button("Rescan", self.rescan))
        folder_actions.append(self.button("Clear folder", self.clear_folder))
        source.append(folder_actions)
        self.count_label = self.label("Choose a folder to show image previews.")
        self.count_label.add_css_class("wallpaper-muted")
        source.append(self.count_label)
        root.append(source)

        preview = self.section(
            "Now on your desktop",
            "The active wallpaper and saved desktop appearance palette are shown here.",
        )
        self.preview_picture = Gtk.Picture()
        self.preview_picture.set_can_shrink(True)
        self.preview_picture.set_size_request(-1, 330)
        self.preview_picture.set_content_fit(Gtk.ContentFit.CONTAIN)
        self.preview_picture.add_css_class("wallpaper-preview")
        self.preview_caption = self.label("No image selected.")
        self.preview_caption.add_css_class("wallpaper-muted")
        preview.append(self.preview_picture)
        preview.append(self.preview_caption)
        self.palette_label = self.label("Saved desktop palette: not configured yet.")
        preview.append(self.palette_label)
        root.append(preview)

        gallery_card = self.section(
            "Browse your wallpapers",
            "Select a thumbnail to apply it immediately without changing the desktop appearance.",
        )
        self.gallery = Gtk.FlowBox()
        self.gallery.set_selection_mode(Gtk.SelectionMode.NONE)
        self.gallery.set_homogeneous(True)
        self.gallery.set_min_children_per_line(2)
        self.gallery.set_max_children_per_line(6)
        self.gallery.set_row_spacing(10)
        self.gallery.set_column_spacing(10)
        gallery_card.append(self.gallery)
        gallery_nav = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.gallery_previous = self.button("Previous previews", self.previous_preview_page)
        self.gallery_page_label = self.label("No previews")
        self.gallery_page_label.add_css_class("wallpaper-muted")
        self.gallery_next = self.button("More previews", self.next_preview_page)
        gallery_nav.append(self.gallery_previous)
        gallery_nav.append(self.gallery_page_label)
        gallery_nav.append(self.gallery_next)
        gallery_card.append(gallery_nav)
        root.append(gallery_card)

        rotation = self.section(
            "Automatic rotation",
            "Choose how often the wallpaper changes. The desktop appearance stays unchanged.",
        )
        self.interval = Gtk.DropDown.new_from_strings(
            ["1 minute", "5 minutes", "10 minutes", "15 minutes", "30 minutes", "1 hour", "Custom"]
        )
        self.custom = Gtk.SpinButton.new_with_range(1, 1440, 1)
        self.interval.connect("notify::selected", self.interval_changed)
        self.order = Gtk.DropDown.new_from_strings(["Sequential", "Random"])
        grid = Gtk.Grid(column_spacing=14, row_spacing=10)
        grid.set_hexpand(True)
        for row, (title, control) in enumerate((
            ("Rotation interval", self.interval),
            ("Custom interval (minutes)", self.custom),
            ("Wallpaper order", self.order),
        )):
            grid.attach(self.label(title), 0, row, 1, 1)
            grid.attach(control, 1, row, 1, 1)
        rotation.append(grid)

        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        actions.append(self.button("Save settings", self.save_options))
        actions.append(self.button("Previous wallpaper", self.previous))
        actions.append(self.button("Next wallpaper", self.next))
        self.toggle = self.button("Start automatic rotation", self.toggle_rotation)
        self.toggle.add_css_class("wallpaper-primary")
        actions.append(self.toggle)
        rotation.append(actions)
        self.schedule_label = self.label("Automatic rotation is paused.")
        self.schedule_label.add_css_class("wallpaper-muted")
        rotation.append(self.schedule_label)
        root.append(rotation)

        acceptance = self.section("Live-session acceptance")
        acceptance_expander = Gtk.Expander(label="Read-only desktop diagnostics")
        acceptance_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        acceptance_box.append(self.label(
            "These checks inspect the current graphical session. They do not change wallpapers, "
            "reload services, capture the screen or modify settings."
        ))
        acceptance_box.append(self.button("Run live checks", self.run_live_checks))
        self.live_check_label = self.label("Not checked in this desktop session.")
        self.live_check_label.set_selectable(True)
        acceptance_box.append(self.live_check_label)
        acceptance_box.append(self.label(
            "For timed acceptance, select 1 minute, start rotation and observe one scheduled change."
        ))
        acceptance_expander.set_child(acceptance_box)
        acceptance.append(acceptance_expander)
        root.append(acceptance)

        self.status = self.label("")
        self.status.set_selectable(True)
        self.status.add_css_class("wallpaper-status")
        root.append(self.status)

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_child(root)
        self.window.set_child(scroller)
        self.load_controls()
        self.refresh()
        self.window.present()

    def interval_changed(self, *_args):
        self.custom.set_sensitive(self.interval.get_selected() == 6)

    def load_controls(self):
        seconds = int(self.prefs["interval_seconds"])
        standard = {60: 0, 300: 1, 600: 2, 900: 3, 1800: 4, 3600: 5}
        self.interval.set_selected(standard.get(seconds, 6))
        self.custom.set_value(max(1, seconds // 60))
        self.custom.set_sensitive(self.interval.get_selected() == 6)
        self.order.set_selected(0 if self.prefs["order"] == "sequential" else 1)
        self.toggle.set_label("Pause automatic rotation" if self.prefs["active"] else "Start automatic rotation")
        self.update_schedule_label()

    def update_schedule_label(self):
        due = int(self.prefs.get("next_change", 0))
        if self.prefs.get("active") and due:
            when = datetime.fromtimestamp(due).astimezone()
            self.schedule_label.set_text(
                "Automatic rotation is ON · Next change: " + when.strftime("%a %d %b, %H:%M")
            )
        elif self.prefs.get("last_error"):
            self.schedule_label.set_text("Rotation paused: " + str(self.prefs["last_error"]))
        elif self.prefs.get("folder"):
            self.schedule_label.set_text("Automatic rotation is OFF · press Start automatic rotation to enable it.")
        else:
            self.schedule_label.set_text("Choose a folder before starting automatic rotation.")

    def _set_picture(self, path):
        if path is None:
            self.preview_picture.set_paintable(None)
            return
        try:
            pixbuf = self.GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), 1100, 520, True)
            self.preview_picture.set_paintable(self.Gdk.Texture.new_for_pixbuf(pixbuf))
        except Exception:
            self.preview_picture.set_paintable(None)

    def _clear_gallery(self):
        child = self.gallery.get_first_child()
        while child is not None:
            following = child.get_next_sibling()
            self.gallery.remove(child)
            child = following

    def _make_thumbnail(self, path):
        Gtk = self.Gtk
        tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        picture = Gtk.Picture()
        picture.set_can_shrink(True)
        picture.set_size_request(145, 92)
        picture.set_content_fit(Gtk.ContentFit.COVER)
        try:
            pixbuf = self.GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), 220, 140, True)
            picture.set_paintable(self.Gdk.Texture.new_for_pixbuf(pixbuf))
            tile.append(picture)
        except Exception:
            placeholder = Gtk.Image.new_from_icon_name("image-missing")
            placeholder.set_pixel_size(48)
            tile.append(placeholder)
        name = Gtk.Label(label=path.name, xalign=0.5, wrap=True)
        name.set_max_width_chars(22)
        name.set_lines(2)
        tile.append(name)
        button = Gtk.Button()
        button.set_child(tile)
        button.set_size_request(160, -1)
        button.set_tooltip_text(str(path))
        button.add_css_class("wallpaper-thumbnail")
        if str(path) == str(self.prefs.get("current", "")):
            button.add_css_class("current")
        button.connect("clicked", self.select_image, path)
        self.gallery.append(button)

    def render_gallery(self):
        self._clear_gallery()
        total = len(self.images)
        pages = max(1, (total + self.PREVIEW_PAGE_SIZE - 1) // self.PREVIEW_PAGE_SIZE)
        self.preview_page = min(self.preview_page, pages - 1)
        start = self.preview_page * self.PREVIEW_PAGE_SIZE
        stop = min(total, start + self.PREVIEW_PAGE_SIZE)
        for path in self.images[start:stop]:
            self._make_thumbnail(path)
        self.gallery_page_label.set_text(
            f"Previews {start + 1}–{stop} of {total} · page {self.preview_page + 1}/{pages}"
            if total else "No image previews"
        )
        self.gallery_previous.set_sensitive(self.preview_page > 0)
        self.gallery_next.set_sensitive(self.preview_page + 1 < pages)

    def refresh(self):
        self.ensure_palette_monitor()
        self.apply_accent_css()
        folder = str(self.prefs["folder"])
        self.folder_label.set_text(folder or "No folder selected")
        if not folder:
            self.images = []
            self.count_label.set_text("Choose a folder to show image previews.")
            self._set_picture(None)
            self.preview_caption.set_text("No image selected.")
            self.palette_label.set_text("Saved desktop palette: not configured yet.")
            self.render_gallery()
            self.update_schedule_label()
            return
        try:
            self.images = engine.scan_folder(folder)
            self.count_label.set_text(f"{len(self.images)} supported image file(s) · thumbnails load 24 at a time.")
            current = str(self.prefs.get("current", ""))
            current_path = next((path for path in self.images if str(path) == current), None)
            preview_path = current_path or (self.images[0] if self.images else None)
            self._set_picture(preview_path)
            if current_path is not None:
                self.preview_caption.set_text(f"Currently applied: {current_path.name}")
            elif preview_path is not None:
                self.preview_caption.set_text(f"Preview only — not yet applied: {preview_path.name}")
            else:
                self.preview_caption.set_text("No supported images were found in this folder.")
            palette = engine.load_palette()
            self.palette_label.set_text(
                f"Saved accent {palette['accent']} · Secondary {palette['secondary']} · {palette['mode'].title()}"
                if palette else "Saved desktop palette: not configured yet."
            )
            self.render_gallery()
            self.update_schedule_label()
        except (engine.WallpaperError, OSError) as exc:
            self.images = []
            self.count_label.set_text(str(exc))
            self._set_picture(None)
            self.preview_caption.set_text("Preview unavailable.")
            self.render_gallery()
            self.status_text(str(exc))
            self.update_schedule_label()

    def run_live_checks(self, *_args):
        try:
            live = session.collect_session()
            wallpaper = session.collect_wallpaper_state()
            lines = [
                f"Session: {live['status']}",
                f"Wallpaper state: {wallpaper['status']}",
                f"Image files: {wallpaper['image_count']}",
                f"Current image decoded: {'yes' if wallpaper['image_decodes'] else 'no'}",
                f"Saved desktop palette available: {'yes' if wallpaper['saved_desktop_palette_available'] else 'no'}",
                f"Saved accent hues allowed: {'yes' if wallpaper['accent_hues_allowed'] else 'no'}",
            ]
            for name, state in wallpaper.get("consumers", {}).items():
                if isinstance(state, dict):
                    result = "OK" if state.get("matches_accent") else (
                        "not installed" if not state.get("required", True) else "needs attention"
                    )
                    lines.append(f"{name}: {result}")
            for blocker in live.get("blockers", []):
                lines.append(f"Session blocker: {blocker}")
            for blocker in wallpaper.get("blockers", []):
                lines.append(f"Wallpaper blocker: {blocker}")
            if live["status"] == "ready_for_manual_visual_acceptance" and wallpaper["status"] == "ready":
                lines.insert(0, "READY — wallpaper changes are isolated and the saved desktop appearance is consistent.")
            else:
                lines.insert(0, "NOT READY — resolve the items below before visual acceptance.")
            self.live_check_label.set_text("\n".join(lines))
            self.status_text("Read-only live checks complete; the desktop was not changed.")
        except Exception as exc:
            self.live_check_label.set_text(f"Live checks could not complete: {exc}")
            self.status_text("Live acceptance diagnostics failed without changing desktop state.")

    def choose_folder(self, *_args):
        Gtk = self.Gtk
        chooser = Gtk.FileChooserNative.new(
            "Choose wallpaper folder", self.window, Gtk.FileChooserAction.SELECT_FOLDER,
            "Select folder", "Cancel",
        )
        chooser.connect("response", self.folder_response)
        self.chooser = chooser
        chooser.show()

    def folder_response(self, chooser, response):
        if response == self.Gtk.ResponseType.ACCEPT:
            selected = chooser.get_file()
            value = selected.get_path() if selected else ""
            try:
                folder = engine.validate_folder(value)
                self.prefs = engine.save_preferences(dict(
                    self.prefs, folder=str(folder), current="", history=[], next_change=0, last_error=""
                ))
                self.preview_page = 0
                self.refresh()
                if not self.images:
                    self.status_text("Folder saved, but it contains no supported images.")
                else:
                    first = self.images[0]
                    try:
                        self.prefs = engine.apply_image(first)
                        self.load_controls()
                        self.refresh()
                        if self.prefs["active"]:
                            self.status_text(f"Folder ready — applied {first.name}; automatic rotation remains enabled.")
                        else:
                            self.status_text(
                                f"Folder ready — applied {first.name}. Set an interval and press Start automatic rotation."
                            )
                    except (engine.WallpaperError, OSError) as exc:
                        self.status_text(
                            f"Folder saved and previews are ready, but the first wallpaper could not be applied: {exc}"
                        )
            except engine.WallpaperError as exc:
                self.status_text(str(exc))
        chooser.destroy()
        self.chooser = None

    def clear_folder(self, *_args):
        try:
            self.prefs = engine.clear_folder()
            self.preview_page = 0
            self.load_controls()
            self.refresh()
            self.status_text("Folder cleared and rotation paused. The current desktop wallpaper remains displayed.")
        except (engine.WallpaperError, OSError) as exc:
            self.status_text(f"Could not clear folder: {exc}")

    def rescan(self, *_args):
        self.prefs = engine.load_preferences()
        self.refresh()
        self.status_text(f"Folder scan complete: {len(self.images)} image file(s).")

    def previous_preview_page(self, *_args):
        if self.preview_page > 0:
            self.preview_page -= 1
            self.render_gallery()

    def next_preview_page(self, *_args):
        if (self.preview_page + 1) * self.PREVIEW_PAGE_SIZE < len(self.images):
            self.preview_page += 1
            self.render_gallery()

    def _control_preferences(self):
        values = (60, 300, 600, 900, 1800, 3600)
        index = self.interval.get_selected()
        seconds = values[index] if index < len(values) else self.custom.get_value_as_int() * 60
        return {
            "interval_seconds": seconds,
            "order": "sequential" if self.order.get_selected() == 0 else "random",
        }

    def save_options(self, *_args):
        prefs = dict(self.prefs, **self._control_preferences())
        if prefs["active"]:
            prefs["next_change"] = 0
        try:
            self.prefs = engine.save_preferences(prefs)
            if self.prefs["active"]:
                self.prefs = engine.set_rotation_active(True)
            self.load_controls()
            self.status_text("Rotation settings saved.")
        except (engine.WallpaperError, OSError) as exc:
            self.status_text(f"Could not save rotation settings: {exc}")

    def rotate(self, direction):
        try:
            self.prefs = engine.rotate(direction)
            self.refresh()
            self.status_text("Wallpaper changed; the saved desktop appearance stayed unchanged.")
        except (engine.WallpaperError, OSError) as exc:
            self.status_text(str(exc))

    def select_image(self, _button, path):
        try:
            self.prefs = engine.apply_image(path)
            self.refresh()
            self.status_text(f"Applied {path.name}; saved desktop colors remained unchanged.")
        except (engine.WallpaperError, OSError) as exc:
            self.status_text(f"Could not apply {path.name}: {exc}")

    def next(self, *_args):
        self.rotate("next")

    def previous(self, *_args):
        self.rotate("previous")

    def toggle_rotation(self, *_args):
        try:
            was_active = bool(self.prefs["active"])
            self.prefs = engine.save_preferences(dict(self.prefs, **self._control_preferences()))
            self.prefs = engine.set_rotation_active(not was_active)
            self.load_controls()
            self.refresh()
            self.status_text(
                "Automatic rotation started." if self.prefs["active"] else "Automatic rotation paused."
            )
        except (engine.WallpaperError, OSError) as exc:
            self.status_text(f"Rotation state unchanged: {exc}")


def main():
    try:
        return WallpaperApplication().app.run([])
    except RuntimeError as exc:
        print(f"Wallpaper could not start: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
