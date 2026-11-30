from pathlib import Path
import sys
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from customization.audio import (  # noqa: E402
    AudioControlError,
    list_devices,
    parse_wpctl_list,
    set_default_device,
    status_data,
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
