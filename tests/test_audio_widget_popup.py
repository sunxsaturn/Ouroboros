from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class WaybarAudioPopupTests(unittest.TestCase):
    def test_audio_popup_is_single_instance_and_contains_both_device_selectors(self):
        source = (ROOT / "scripts/settings/audio.py").read_text(encoding="utf-8")
        popup = source.split("def run_volume_slider() -> None:", 1)[1].split(
            "\ndef main(argv:", 1
        )[0]
        self.assertIn('application_id="org.ouroboros.AudioControls"', popup)
        self.assertIn("Gio.ApplicationFlags.DEFAULT_FLAGS", popup)
        self.assertNotIn("Gio.ApplicationFlags.NON_UNIQUE", popup)
        self.assertIn("Gtk.DropDown.new", popup)
        self.assertIn('add_endpoint_section("output", "Playback output")', popup)
        self.assertIn('add_endpoint_section("input", "Microphone input")', popup)
        self.assertIn("set_default_device(kind, target.object_id)", popup)
        self.assertIn("set_device_volume(kind, device.object_id", popup)
        self.assertIn("set_device_muted(", popup)
        self.assertIn("existing_windows[0].present()", popup)

    def test_waybar_click_and_right_click_open_the_same_combined_popup(self):
        config = (ROOT / "config/waybar/config.jsonc").read_text(encoding="utf-8")
        module = config.split('"custom/audio": {', 1)[1].split("\n  },", 1)[0]
        self.assertIn('"on-click":', module)
        self.assertIn('"on-click-right":', module)
        self.assertIn('"on-click": "@PYTHON@ @SETTINGS_ROOT@/scripts/settings/audio.py --volume",', config)
        self.assertIn('"on-click-right": "@PYTHON@ @SETTINGS_ROOT@/scripts/settings/audio.py --volume",', config)


if __name__ == "__main__":
    unittest.main()
