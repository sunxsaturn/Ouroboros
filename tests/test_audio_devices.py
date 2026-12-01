from pathlib import Path
import sys
import subprocess
import unittest
import os
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from settings.audio import (  # noqa: E402
    AudioControlError,
    AudioDevice,
    list_devices,
    parse_wpctl_list,
    set_default_device,
    status_data,
    status_data_for_kind,
    run_menu,
    _choose_fuzzel,
    _fuzzel_position,
)


SINKS = (
    "ID\tNAME\tTYPE\tDEFAULT\n"
    "52\talsa_output.usb-Logitech_H510.analog-stereo\tAudio/Sink\t*\n"
    "61\talsa_output.pci-0000_0b_00.4.analog-stereo\tAudio/Sink\t\n"
)
SOURCES = (
    "ID\tNAME\tTYPE\tDEFAULT\n"
    "53\talsa_input.usb-Logitech_H510.mono-fallback\tAudio/Source\t*\n"
)


class AudioDeviceParserTests(unittest.TestCase):
    def test_parse_wpctl_list_recognizes_default_sink_and_source(self):
        sinks = parse_wpctl_list(SINKS, "output")
        sources = parse_wpctl_list(SOURCES, "input")
        self.assertEqual([device.object_id for device in sinks], [52, 61])
        self.assertEqual(sinks[0].name, "alsa_output.usb-Logitech_H510.analog-stereo")
        self.assertTrue(sinks[0].is_default)
        self.assertFalse(sinks[1].is_default)
        self.assertEqual(sources[0].kind, "input")
        self.assertTrue(sources[0].is_default)

    def test_parser_ignores_headers_malformed_and_duplicate_rows(self):
        rows = (
            "Object ID\tName\tType\tDefault\n"
            "x\tbad\tAudio/Sink\t\n"
            "52\tfirst\tAudio/Sink\t*\n"
            "52\tduplicate\tAudio/Sink\t\n"
            "70\tnot-a-sink\tAudio/Source\t\n"
        )
        devices = parse_wpctl_list(rows, "output")
        self.assertEqual(len(devices), 1)
        self.assertEqual(devices[0].name, "first")

    def test_parser_rejects_invalid_kind(self):
        with self.assertRaises(ValueError):
            parse_wpctl_list(SINKS, "monitor")


class AudioDeviceSwitchTests(unittest.TestCase):
    def test_set_default_rechecks_device_and_confirms_selection(self):
        calls = []
        listing_count = 0

        def runner(argv, **kwargs):
            nonlocal listing_count
            calls.append(argv)
            if argv[:3] == ["wpctl", "list", "audio"]:
                listing_count += 1
                return subprocess.CompletedProcess(
                    argv, 0, stdout=SINKS if listing_count == 1 else SINKS.replace("\t\n", "\t*\n"), stderr=""
                )
            return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

        set_default_device("output", 61, runner=runner)
        self.assertIn(["wpctl", "set-default", "61"], calls)

    def test_stale_device_id_is_rejected_without_set_default(self):
        calls = []

        def runner(argv, **kwargs):
            calls.append(argv)
            return subprocess.CompletedProcess(argv, 0, stdout=SINKS, stderr="")

        with self.assertRaises(AudioControlError):
            set_default_device("output", 999, runner=runner)
        self.assertFalse(any(call[:2] == ["wpctl", "set-default"] for call in calls))

    def test_separate_status_entries_exist_for_waybar_audio_drawer(self):
        def runner(argv, **kwargs):
            output = SINKS if argv[-1] == "sinks" else SOURCES
            return subprocess.CompletedProcess(argv, 0, stdout=output, stderr="")

        output = status_data_for_kind("output", runner=runner)
        microphone = status_data_for_kind("input", runner=runner)
        self.assertIn("OUT", output["text"])
        self.assertIn("MIC", microphone["text"])
        self.assertIn("Logitech", output["tooltip"])
        self.assertIn("Logitech", microphone["tooltip"])

    def test_fuzzel_popup_uses_safe_top_bar_fallback_when_config_is_absent(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary)
            with patch("settings.audio.Path.home", return_value=home), patch.dict(
                os.environ, {"XDG_CONFIG_HOME": str(home / ".config")}
            ):
                anchor, margins = _fuzzel_position()
        self.assertEqual(anchor, "top-right")
        self.assertEqual(margins, ["--y-margin", "44", "--x-margin", "12"])

    def test_device_picker_is_anchored_to_waybar(self):
        captured = {}
        def runner(argv, **kwargs):
            captured["argv"] = argv
            captured["input"] = kwargs["input"]
            return subprocess.CompletedProcess(argv, 0, stdout="Speaker (#52)\n", stderr="")

        with patch("settings.audio._fuzzel_position", return_value=("top-right", ["--y-margin", "44", "--x-margin", "12"])):
            selected = _choose_fuzzel([("Speaker", 52)], "Audio · choose device", runner=runner)
        self.assertEqual(selected, 52)
        self.assertIn("--anchor", captured["argv"])
        self.assertIn("top-right", captured["argv"])
        self.assertIn("--y-margin", captured["argv"])
        self.assertIn("Speaker  (#52)", captured["input"])

    def test_run_menu_uses_one_combined_dropdown_for_outputs_and_inputs(self):
        outputs = [
            AudioDevice(52, "Logitech H510 Speakers", "output", True),
            AudioDevice(61, "DisplayPort Audio", "output", False),
        ]
        inputs = [
            AudioDevice(53, "Logitech H510 Microphone", "input", True),
        ]
        with patch("settings.audio.list_devices", side_effect=[outputs, inputs]), patch(
            "settings.audio._choose_fuzzel", return_value=61
        ) as dropdown, patch("settings.audio.set_default_device") as set_default:
            result = run_menu()
        self.assertEqual(dropdown.call_count, 1)
        choices = dropdown.call_args.args[0]
        self.assertTrue(any(label.startswith("OUTPUT") for label, _ in choices))
        self.assertTrue(any(label.startswith("MIC") for label, _ in choices))
        set_default.assert_called_once_with("output", 61, runner=subprocess.run)
        self.assertIn("Default output changed to DisplayPort Audio", result)

    def test_status_data_includes_active_input_and_output(self):
        def runner(argv, **kwargs):
            output = SINKS if argv[-1] == "sinks" else SOURCES
            return subprocess.CompletedProcess(argv, 0, stdout=output, stderr="")

        result = status_data(runner=runner)
        self.assertIn("OUT", result["text"])
        self.assertIn("IN", result["text"])
        self.assertEqual(result["class"], "audio-ok")
        self.assertIn("Playback:", result["tooltip"])


if __name__ == "__main__":
    unittest.main()
