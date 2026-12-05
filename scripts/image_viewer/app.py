#!/usr/bin/env python3
"""A simple GTK4 image viewer with native pixel-dimension reporting."""
from __future__ import annotations

from pathlib import Path
import re
import sys
from typing import Callable, Sequence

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
IMAGE_FILE_SUFFIXES = frozenset({
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp",
    ".tif", ".tiff", ".avif",
})


def format_resolution(width: int, height: int) -> str:
    """Format original image dimensions, rejecting invalid or boolean values."""
    if (
        isinstance(width, bool) or isinstance(height, bool)
        or not isinstance(width, int) or not isinstance(height, int)
        or width <= 0 or height <= 0
    ):
        raise ValueError("Image dimensions must be positive integers.")
    return f"{width} × {height} px"


def natural_sort_key(path: Path):
    """Sort numbered filenames naturally, so 2 comes before 10."""
    parts = re.split(r"(\d+)", path.name.casefold())
    key = tuple((1, int(part)) if part.isdigit() else (0, part) for part in parts)
    return key, path.name.casefold()


def collect_folder_images(folder: str | Path) -> list[Path]:
    """Return supported image files directly inside a folder, in natural order."""
    try:
        root = Path(folder).expanduser().absolute()
    except (OSError, RuntimeError, TypeError, ValueError):
        return []
    if not root.is_dir():
        return []

    images: list[Path] = []
    seen_targets: set[Path] = set()
    try:
        for entry in root.iterdir():
            try:
                if not entry.is_file() or entry.suffix.casefold() not in IMAGE_FILE_SUFFIXES:
                    continue
                target = entry.resolve(strict=True)
                candidate = entry.absolute()
            except (OSError, RuntimeError):
                continue
            if target not in seen_targets:
                seen_targets.add(target)
                images.append(candidate)
    except OSError:
        return []
    return sorted(images, key=natural_sort_key)


def build_image_sequence(values: Sequence[str | Path]) -> tuple[list[Path], int]:
    """Expand opened files/directories and keep the explicitly opened image selected."""
    inputs: list[Path] = []
    seen_inputs: set[Path] = set()
    for value in values:
        try:
            path = Path(value).expanduser().absolute()
        except (OSError, RuntimeError, TypeError, ValueError):
            continue
        if (path.is_file() or path.is_dir()) and path not in seen_inputs:
            seen_inputs.add(path)
            inputs.append(path)

    if not inputs:
        return [], -1

    roots: list[Path] = []
    explicitly_opened: list[Path] = []
    for path in inputs:
        root = path if path.is_dir() else path.parent
        if root not in roots:
            roots.append(root)
        if path.is_file():
            explicitly_opened.append(path)

    sequence: list[Path] = []
    seen_images: set[Path] = set()
    for root in roots:
        for image_path in collect_folder_images(root):
            if image_path not in seen_images:
                seen_images.add(image_path)
                sequence.append(image_path)

    # Keep an explicitly opened file even when it has an uncommon extension.
    for path in explicitly_opened:
        if path not in seen_images:
            seen_images.add(path)
            sequence.append(path)

    # One folder is a single natural sequence; multiple folders keep input order.
    if len(roots) == 1:
        sequence.sort(key=natural_sort_key)

    if explicitly_opened and explicitly_opened[0] in sequence:
        current_index = sequence.index(explicitly_opened[0])
    else:
        current_index = 0 if sequence else -1
    return sequence, current_index


def move_image_to_trash(
    path: str | Path,
    *,
    gio_file_factory: Callable[[str], object] | None = None,
) -> None:
    """Move one existing local image to the desktop Trash; never permanently delete it."""
    candidate = Path(path).expanduser()
    if not candidate.is_file():
        raise FileNotFoundError(f"The image no longer exists: {candidate}")

    if gio_file_factory is None:
        try:
            import gi
            gi.require_version("Gio", "2.0")
            from gi.repository import Gio
        except (ImportError, ValueError) as exc:
            raise RuntimeError(f"GIO is required for Trash support ({exc}).") from exc
        gio_file_factory = Gio.File.new_for_path

    trash_file = gio_file_factory(str(candidate))
    try:
        moved = trash_file.trash(None)
    except Exception as exc:
        raise OSError(f"Could not move {candidate.name} to Trash: {exc}") from exc
    if not moved:
        raise OSError(f"The desktop Trash refused {candidate.name}; the image was not deleted.")



def create_trash_confirmation_dialog(gtk_module, path: str | Path):
    """Build a Trash confirmation dialog using PyGObject's supported constructor."""
    dialog = gtk_module.AlertDialog()
    dialog.set_message("Move this image to Trash?")
    dialog.set_detail(
        f"{Path(path).name} will be moved to the desktop Trash and can be restored later."
    )
    dialog.set_buttons(["Cancel", "Move to Trash"])
    dialog.set_cancel_button(0)
    dialog.set_default_button(0)
    return dialog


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
            self.delete_button = None
            self.delete_dialog = None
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

            self.delete_button = Gtk.Button(label="Move to Trash")
            self.delete_button.add_css_class("destructive-action")
            self.delete_button.set_tooltip_text(
                "Move the current image to Trash; it can be restored later."
            )
            self.delete_button.set_sensitive(False)
            self.delete_button.connect("clicked", lambda *_args: self.request_trash_current())
            header.pack_end(self.delete_button)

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
            selected, current_index = build_image_sequence(values)
            if not selected:
                self.message.set_text("No readable local image files were selected or found.")
                return
            self.files = selected
            self.index = current_index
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
                self.delete_button.set_sensitive(path.is_file())
                return

            self.picture.set_paintable(texture)
            self.window.set_title(f"{path.name} — Image Viewer")
            count = f"{self.index + 1} of {len(self.files)}"
            self.details.set_text(f"{path.name}  ·  {resolution}  ·  {count}")
            self.message.set_text(
                "Images in the opened folder are sorted by filename; subfolders are not scanned."
            )
            self.previous_button.set_sensitive(self.index > 0)
            self.next_button.set_sensitive(self.index + 1 < len(self.files))
            self.delete_button.set_sensitive(path.is_file())

        def show_relative(self, offset: int) -> None:
            if not self.files:
                return
            target = self.index + offset
            if 0 <= target < len(self.files):
                self.index = target
                self.show_current()

        def request_trash_current(self) -> None:
            if not self.files or not 0 <= self.index < len(self.files):
                return
            path = self.files[self.index]
            if not path.is_file():
                self.message.set_text("This image is no longer available.")
                self.delete_button.set_sensitive(False)
                return

            dialog = create_trash_confirmation_dialog(Gtk, path)
            self.delete_dialog = dialog
            dialog.choose(self.window, None, self.on_trash_response, str(path))

        def on_trash_response(self, dialog, result, path_value: str) -> None:
            self.delete_dialog = None
            try:
                response = dialog.choose_finish(result)
            except Exception as exc:
                self.message.set_text(f"Could not confirm the Trash action: {exc}")
                return
            if response != 1:
                return

            path = Path(path_value)
            try:
                move_image_to_trash(path)
            except Exception as exc:
                self.message.set_text(str(exc))
                return

            try:
                removed_index = self.files.index(path)
            except ValueError:
                self.message.set_text(f"Moved {path.name} to Trash.")
                return
            del self.files[removed_index]

            if not self.files:
                self.index = -1
                self.picture.set_paintable(None)
                self.window.set_title("Image Viewer")
                self.details.set_text("No images remain in this folder.")
                self.message.set_text(f"Moved {path.name} to Trash.")
                self.previous_button.set_sensitive(False)
                self.next_button.set_sensitive(False)
                self.delete_button.set_sensitive(False)
                return

            self.index = min(removed_index, len(self.files) - 1)
            self.show_current()
            self.message.set_text(f"Moved {path.name} to Trash.")

    application = ImageViewer()
    arguments = list(sys.argv if argv is None else [sys.argv[0], *argv])
    return application.run(arguments)


if __name__ == "__main__":
    raise SystemExit(main())
