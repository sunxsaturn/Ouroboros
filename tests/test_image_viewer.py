from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from image_viewer.app import APP_ID, format_resolution  # noqa: E402


class ImageViewerTests(unittest.TestCase):
    def test_resolution_reports_original_pixel_dimensions(self):
        self.assertEqual(format_resolution(2560, 1440), "2560 × 1440 px")
        self.assertEqual(format_resolution(1, 1), "1 × 1 px")

    def test_resolution_rejects_invalid_dimensions(self):
        for width, height in ((0, 100), (100, 0), (-1, 2), (True, 10), (10, False), ("4", 2)):
            with self.subTest(width=width, height=height):
                with self.assertRaises(ValueError):
                    format_resolution(width, height)

    def test_viewer_is_a_unique_gtk_file_open_application(self):
        source = (ROOT / "scripts/image_viewer/app.py").read_text(encoding="utf-8")
        self.assertEqual(APP_ID, "org.ouroboros.ImageViewer")
        self.assertIn("Gio.ApplicationFlags.HANDLES_OPEN", source)
        self.assertIn('self.connect("open", self.on_open)', source)
        self.assertIn("texture.get_width()", source)
        self.assertIn("texture.get_height()", source)
        self.assertNotIn("ApplicationFlags.NON_UNIQUE", source)


if __name__ == "__main__":
    unittest.main()
