#!/usr/bin/env python3
"""A simple GTK4 image viewer with native pixel-dimension reporting."""
from __future__ import annotations

from pathlib import Path
import sys
from typing import Sequence

APP_ID = "org.ouroboros.ImageViewer"
IMAGE_MIME_TYPES = (
    "image/png",
    "image/jpeg",
    "image/webp",
    "image/gif",
    "image/bmp",
    "image/tiff",
    "image/avif",
)


def format_resolution(width: int, height: int) -> str:
    """Format original image dimensions, rejecting invalid or boolean values."""
    if (
        isinstance(width, bool) or isinstance(height, bool)
        or not isinstance(width, int) or not isinstance(height, int)
        or width <= 0 or height <= 0
    ):
        raise ValueError("Image dimensions must be positive integers.")
    return f"{width} × {height} px"


def main(argv: Sequence[str] | None = None) -> int:
    try:
        import gi
        gi.require_version("Gtk", "4.0")
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gio, Gdk, Gtk
    except (ImportError, ValueError) as exc:
        print(f"Image Viewer: GTK4 is required ({exc}).", file=sys.stderr)
        return 2

    class ImageViewer(Gtk.Application):
        def __init__(self) -> None:
            super().__init__(
                application_id=APP_ID,
                flags=Gio.ApplicationFlags.HANDLES_OPEN,
            )
            self.window = None
            self.picture = None
            self.details = None
            self.message = None
            self.previous_button = None
            self.next_button = None
            self.chooser = None
            self.files: list[Path] = []
            self.index = -1
            self.connect("activate", self.on_activate)
            self.connect("open", self.on_open)

        def ensure_window(self) -> None:
            if self.window is not None:
                return
            self.window = Gtk.ApplicationWindow(application=self)
            self.window.set_title("Image Viewer")
            self.window.set_default_size(1080, 760)

            root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            header = Gtk.HeaderBar()
            open_button = Gtk.Button(label="Open")
            open_button.connect("clicked", lambda *_args: self.choose_files())
            header.pack_start(open_button)

            self.previous_button = Gtk.Button(label="Previous")
            self.previous_button.set_sensitive(False)
            self.previous_button.connect("clicked", lambda *_args: self.show_relative(-1))
            header.pack_start(self.previous_button)

            self.next_button = Gtk.Button(label="Next")
            self.next_button.set_sensitive(False)
            self.next_button.connect("clicked", lambda *_args: self.show_relative(1))
            header.pack_start(self.next_button)

            root.append(header)
            scrolled = Gtk.ScrolledWindow()
            scrolled.set_hexpand(True)
            scrolled.set_vexpand(True)
            scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
            self.picture = Gtk.Picture()
            self.picture.set_can_shrink(True)
            self.picture.set_content_fit(Gtk.ContentFit.CONTAIN)
            scrolled.set_child(self.picture)
            root.append(scrolled)

            footer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            footer.set_margin_top(9)
            footer.set_margin_bottom(10)
            footer.set_margin_start(14)
            footer.set_margin_end(14)
            self.details = Gtk.Label(
                label="Open an image to see its original pixel dimensions.",
                xalign=0,
                wrap=True,
            )
            self.details.add_css_class("heading")
            footer.append(self.details)
            self.message = Gtk.Label(label="", xalign=0, wrap=True)
            self.message.add_css_class("dim-label")
            footer.append(self.message)
            root.append(footer)
            self.window.set_child(root)

        def on_activate(self, _application) -> None:
            self.ensure_window()
            self.window.present()
            if self.index < 0 and self.chooser is None:
                self.choose_files()

        def on_open(self, _application, files, _n_files, _hint) -> None:
            paths = []
            for item in files:
                try:
                    path = item.get_path()
                except (AttributeError, TypeError):
                    path = None
                if path:
                    paths.append(path)
            self.ensure_window()
            self.load_files(paths)
            self.window.present()

        def choose_files(self) -> None:
            self.ensure_window()
            if self.chooser is not None:
                self.chooser.show()
                return
            dialog = Gtk.FileChooserNative.new(
                "Open images",
                self.window,
                Gtk.FileChooserAction.OPEN,
                "_Open",
                "_Cancel",
            )
            dialog.set_select_multiple(True)
            image_filter = Gtk.FileFilter()
            image_filter.set_name("Images")
            for mime_type in IMAGE_MIME_TYPES:
                image_filter.add_mime_type(mime_type)
            dialog.add_filter(image_filter)
            dialog.connect("response", self.on_file_chooser_response)
            self.chooser = dialog
            dialog.show()

        def on_file_chooser_response(self, dialog, response) -> None:
            try:
                if response == Gtk.ResponseType.ACCEPT:
                    model = dialog.get_files()
                    paths = []
                    for position in range(model.get_n_items()):
                        file = model.get_item(position)
                        path = file.get_path() if file is not None else None
                        if path:
                            paths.append(path)
                    self.load_files(paths)
            finally:
                dialog.destroy()
                self.chooser = None
            if self.window is not None:
                self.window.present()

        def load_files(self, values: Sequence[str]) -> None:
            selected: list[Path] = []
            seen: set[Path] = set()
            for value in values:
                try:
                    path = Path(value).expanduser().resolve(strict=True)
                except (OSError, RuntimeError):
                    continue
                if path.is_file() and path not in seen:
                    selected.append(path)
                    seen.add(path)
            if not selected:
                self.message.set_text("No readable local image files were selected.")
                return
            self.files = selected
            self.index = 0
            self.show_current()

        def show_current(self) -> None:
            if self.index < 0 or self.index >= len(self.files):
                return
            path = self.files[self.index]
            try:
                texture = Gdk.Texture.new_from_filename(str(path))
                width = texture.get_width()
                height = texture.get_height()
                resolution = format_resolution(width, height)
            except Exception as exc:
                self.picture.set_paintable(None)
                self.details.set_text(path.name)
                self.message.set_text(f"Could not open this image: {exc}")
                self.previous_button.set_sensitive(self.index > 0)
                self.next_button.set_sensitive(self.index + 1 < len(self.files))
                return

            self.picture.set_paintable(texture)
            self.window.set_title(f"{path.name} — Image Viewer")
            count = f"{self.index + 1} of {len(self.files)}"
            self.details.set_text(f"{path.name}  ·  {resolution}  ·  {count}")
            self.message.set_text("Use Previous and Next to browse the selected files.")
            self.previous_button.set_sensitive(self.index > 0)
            self.next_button.set_sensitive(self.index + 1 < len(self.files))

        def show_relative(self, offset: int) -> None:
            if not self.files:
                return
            target = self.index + offset
            if 0 <= target < len(self.files):
                self.index = target
                self.show_current()

    application = ImageViewer()
    arguments = list(sys.argv if argv is None else [sys.argv[0], *argv])
    return application.run(arguments)


if __name__ == "__main__":
    raise SystemExit(main())
