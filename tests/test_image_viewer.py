from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from image_viewer.app import (  # noqa: E402
    APP_ID,
    build_image_sequence,
    collect_folder_images,
    create_trash_confirmation_dialog,
    format_resolution,
    move_image_to_trash,
)


class ImageViewerTests(unittest.TestCase):
    def test_resolution_reports_original_pixel_dimensions(self):
        self.assertEqual(format_resolution(2560, 1440), "2560 × 1440 px")
        self.assertEqual(format_resolution(1, 1), "1 × 1 px")

    def test_resolution_rejects_invalid_dimensions(self):
        for width, height in ((0, 100), (100, 0), (-1, 2), (True, 10), (10, False), ("4", 2)):
            with self.subTest(width=width, height=height):
                with self.assertRaises(ValueError):
                    format_resolution(width, height)

    def test_opening_one_image_discovers_siblings_and_keeps_it_selected(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / "My Wallpapers Sun"
            folder.mkdir()
            for name in (
                "Wallpaper 10.avif", "Wallpaper 2.png", "Wallpaper 1.jpg", "readme.txt"
            ):
                (folder / name).write_bytes(b"test")
            nested = folder / "subfolder"
            nested.mkdir()
            (nested / "Nested wallpaper.png").write_bytes(b"test")

            selected = folder / "Wallpaper 2.png"
            images, index = build_image_sequence([selected])

            self.assertEqual(
                [path.name for path in images],
                ["Wallpaper 1.jpg", "Wallpaper 2.png", "Wallpaper 10.avif"],
            )
            self.assertEqual(index, 1)
            self.assertEqual(images[index], selected)

    def test_opening_a_folder_loads_direct_images_only(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            (folder / "second.webp").write_bytes(b"test")
            (folder / "first.png").write_bytes(b"test")
            (folder / "notes.md").write_text("not an image", encoding="utf-8")
            child = folder / "child"
            child.mkdir()
            (child / "nested.jpg").write_bytes(b"test")

            images, index = build_image_sequence([folder])

            self.assertEqual([path.name for path in images], ["first.png", "second.webp"])
            self.assertEqual(index, 0)
            self.assertEqual(collect_folder_images(folder), images)

    def test_multiple_files_from_one_folder_share_the_folder_sequence(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            paths = [folder / f"image{number}.png" for number in (1, 2, 3)]
            for path in paths:
                path.write_bytes(b"test")

            images, index = build_image_sequence([paths[2], paths[0]])

            self.assertEqual(images, paths)
            self.assertEqual(index, 2)

    def test_move_image_to_trash_uses_desktop_trash_api(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            path = folder / "photo.png"
            path.write_bytes(b"image bytes")
            trash_path = folder / "Trash" / "photo.png"
            trash_path.parent.mkdir()
            calls = []

            class FakeGioFile:
                def trash(self, cancellable):
                    calls.append(cancellable)
                    path.rename(trash_path)
                    return True

            def file_factory(value):
                calls.append(value)
                return FakeGioFile()

            move_image_to_trash(path, gio_file_factory=file_factory)

            self.assertEqual(calls, [str(path), None])
            self.assertFalse(path.exists())
            self.assertEqual(trash_path.read_bytes(), b"image bytes")

    def test_trash_failure_is_reported_without_permanent_delete_fallback(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "photo.png"
            path.write_bytes(b"image bytes")

            class RefusingTrashFile:
                def trash(self, _cancellable):
                    return False

            with self.assertRaisesRegex(OSError, "was not deleted"):
                move_image_to_trash(path, gio_file_factory=lambda _value: RefusingTrashFile())

            self.assertTrue(path.is_file())
            self.assertEqual(path.read_bytes(), b"image bytes")

    def test_missing_image_is_not_sent_to_trash(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "missing.png"
            calls = []
            with self.assertRaises(FileNotFoundError):
                move_image_to_trash(path, gio_file_factory=lambda value: calls.append(value))
            self.assertEqual(calls, [])

    def test_trash_confirmation_dialog_uses_py_gobject_supported_constructor(self):
        import gi
        gi.require_version("Gtk", "4.0")
        from gi.repository import Gtk

        dialog = create_trash_confirmation_dialog(Gtk, Path("holiday photo.png"))

        self.assertEqual(dialog.get_message(), "Move this image to Trash?")
        self.assertEqual(
            dialog.get_detail(),
            "holiday photo.png will be moved to the desktop Trash and can be restored later.",
        )
        self.assertEqual(dialog.get_buttons(), ["Cancel", "Move to Trash"])
        self.assertEqual(dialog.get_cancel_button(), 0)
        self.assertEqual(dialog.get_default_button(), 0)

    def test_trash_action_requires_confirmation_and_updates_folder_sequence(self):
        source = (ROOT / "scripts/image_viewer/app.py").read_text(encoding="utf-8")
        self.assertIn("create_trash_confirmation_dialog(Gtk, path)", source)
        self.assertIn("gtk_module.AlertDialog()", source)
        self.assertNotIn("Gtk.AlertDialog.new(", source)
        self.assertIn("move_image_to_trash(path)", source)
        self.assertIn("del self.files[removed_index]", source)
        self.assertIn("self.index = min(removed_index, len(self.files) - 1)", source)

    def test_viewer_is_a_unique_gtk_file_open_application(self):
        source = (ROOT / "scripts/image_viewer/app.py").read_text(encoding="utf-8")
        self.assertEqual(APP_ID, "org.ouroboros.ImageViewer")
        self.assertIn("Gio.ApplicationFlags.HANDLES_OPEN", source)
        self.assertIn('self.connect("open", self.on_open)', source)
        self.assertIn("build_image_sequence(values)", source)
        self.assertIn("collect_folder_images(root)", source)
        self.assertIn("texture.get_width()", source)
        self.assertIn("texture.get_height()", source)
        self.assertNotIn("ApplicationFlags.NON_UNIQUE", source)


if __name__ == "__main__":
    unittest.main()
