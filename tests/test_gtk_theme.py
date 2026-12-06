from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
THEME = ROOT / "config" / "gtk" / "Ouroboros-Obsidian"
VERSIONS = ("gtk-3.0", "gtk-4.0")


class GtkThemeTests(unittest.TestCase):
    def test_theme_metadata_and_all_variants_are_present(self):
        metadata = (THEME / "index.theme").read_text(encoding="utf-8")
        self.assertIn("Name=Ouroboros Obsidian", metadata)
        self.assertIn("GtkTheme=Ouroboros-Obsidian", metadata)
        self.assertIn("IconTheme=Ouroboros-Arcana", metadata)
        self.assertIn("CursorTheme=Ouroboros-Cursor", metadata)
        for version in VERSIONS:
            for name in ("gtk.css", "gtk-dark.css"):
                path = THEME / version / name
                self.assertTrue(path.is_file(), path)
                css = path.read_text(encoding="utf-8")
                self.assertIn("@define-color accent_bg_color", css)
                self.assertIn("headerbar", css)
                self.assertIn("button", css)
                self.assertIn("entry", css)
                self.assertIn("popover", css)
                self.assertIn("scrollbar", css)

    def test_gtk3_and_gtk4_css_parse_without_provider_warnings(self):
        parser = r'''
import gi
import sys

version = sys.argv[1]
paths = sys.argv[2:]
gi.require_version("Gtk", version)
from gi.repository import Gtk

provider = Gtk.CssProvider()
errors = []

def on_parsing_error(_provider, section, error):
    location = section.get_start_location()
    errors.append(f"{location.get_lines() + 1}:{location.get_line_chars() + 1}: {error}")

provider.connect("parsing-error", on_parsing_error)
for path in paths:
    provider.load_from_path(path)
if errors:
    print("\n".join(errors), file=sys.stderr)
    raise SystemExit(1)
'''
        for version in ("3.0", "4.0"):
            files = [str(THEME / f"gtk-{version}" / name) for name in ("gtk.css", "gtk-dark.css")]
            result = subprocess.run(
                [sys.executable, "-c", parser, version, *files],
                check=False,
                capture_output=True,
                text=True,
                timeout=25,
            )
            self.assertEqual(
                result.returncode,
                0,
                f"GTK {version} rejected an Obsidian stylesheet:\n{result.stderr}\n{result.stdout}",
            )


if __name__ == "__main__":
    unittest.main()
