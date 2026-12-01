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
    load_device_aliases,
    set_device_alias,
    display_device_name,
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

    def test_run_menu_is_a_concise_switcher_for_outputs_and_inputs_only(self):
        outputs = [
            AudioDevice(52, "Logitech H510 Speakers", "output", True),
            AudioDevice(61, "DisplayPort Audio", "output", False),
        ]
        inputs = [AudioDevice(53, "Logitech H510 Microphone", "input", True)]
        with patch("settings.audio.list_devices", side_effect=[outputs, inputs, outputs]), patch(
            "settings.audio._choose_fuzzel", return_value=61
        ) as dropdown, patch("settings.audio.set_default_device") as set_default:
            result = run_menu()
        self.assertEqual(dropdown.call_count, 1)
        labels = [label for label, _device_id in dropdown.call_args.args[0]]
        self.assertTrue(any(label.startswith("OUT ·") for label in labels))
        self.assertTrue(any(label.startswith("MIC ·") for label in labels))
        self.assertFalse(any("RENAME" in label or "RESTORE" in label for label in labels))
        self.assertFalse(any("name" in label.lower() for label in labels))
        set_default.assert_called_once_with("output", 61, runner=subprocess.run)
        self.assertIn("Default output changed to DisplayPort Audio", result)

    def test_run_menu_displays_saved_friendly_names_but_only_switches_device(self):
        outputs = [AudioDevice(52, "alsa_output.usb-Logitech_H510.analog-stereo", "output", True)]
        inputs = [AudioDevice(53, "alsa_input.usb-Logitech_H510.mono-fallback", "input", True)]
        aliases = {"output": {outputs[0].name: "Desk Speakers"}, "input": {inputs[0].name: "Studio Mic"}}
        with patch("settings.audio.list_devices", side_effect=[outputs, inputs, outputs]), patch(
            "settings.audio.load_device_aliases", return_value=aliases
        ), patch("settings.audio._choose_fuzzel", return_value=52) as dropdown, patch(
            "settings.audio.set_default_device"
        ):
            run_menu()
        labels = [label for label, _device_id in dropdown.call_args.args[0]]
        self.assertTrue(any("Desk Speakers" in label for label in labels))
        self.assertTrue(any("Studio Mic" in label for label in labels))
        self.assertFalse(any(label.startswith("RENAME") for label in labels))

    def test_aliases_persist_with_private_permissions_and_use_stable_device_names(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary)
            device = AudioDevice(52, "alsa_output.usb-Logitech_H510.analog-stereo", "output", True)
            with patch("settings.audio.Path.home", return_value=home), patch.dict(
                os.environ, {"XDG_CONFIG_HOME": str(home / ".config")}
            ):
                set_device_alias(device, "Desk Speakers")
                self.assertEqual(display_device_name(device), "Desk Speakers")
                self.assertEqual(load_device_aliases()["output"][device.name], "Desk Speakers")
                saved = home / ".config/arch-hyprland-desktop/audio-device-aliases.json"
                self.assertEqual(saved.stat().st_mode & 0o777, 0o600)
                set_device_alias(device, None)
                self.assertEqual(display_device_name(device), device.name)

    def test_alias_storage_rejects_symlinked_config_path(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary)
            real = home / "real"
            real.mkdir()
            (home / ".config").symlink_to(real, target_is_directory=True)
            with patch("settings.audio.Path.home", return_value=home), patch.dict(
                os.environ, {"XDG_CONFIG_HOME": str(home / ".config")}
            ):
                with self.assertRaises(AudioControlError):
                    set_device_alias(AudioDevice(52, "speaker", "output"), "Desk")

    def test_alias_validation_rejects_control_characters_and_empty_names(self):
        from settings.audio import _normalize_alias
        for invalid in ("", "   ", "bad\nname", "bad\tname"):
            with self.assertRaises(ValueError):
                _normalize_alias(invalid)

    def test_alias_rename_prompt_is_anchored_and_returns_user_text(self):
        captured = {}
        def runner(argv, **kwargs):
            captured["argv"] = argv
            return subprocess.CompletedProcess(argv, 0, stdout="Desk Speakers\n", stderr="")
        with patch("settings.audio._fuzzel_position", return_value=("top-right", ["--y-margin", "44", "--x-margin", "12"])):
            self.assertEqual(_prompt_fuzzel_text("Old name", runner=runner), "Desk Speakers")
        self.assertIn("--anchor", captured["argv"])
        self.assertIn("top-right", captured["argv"])

    def test_run_menu_rename_changes_only_saved_alias(self):
        outputs = [AudioDevice(52, "alsa_output.usb-Logitech_H510.analog-stereo", "output", True)]
        inputs = [AudioDevice(53, "alsa_input.usb-Logitech_H510.mono-fallback", "input", True)]
        with patch("settings.audio.list_devices", side_effect=[outputs, inputs, outputs]), patch(
            "settings.audio._choose_fuzzel_option", return_value="rename:output:52"
        ), patch("settings.audio._prompt_fuzzel_text", return_value="Desk Speakers"), patch(
            "settings.audio.set_device_alias"
        ) as save_alias, patch("settings.audio.set_default_device") as set_default:
            result = run_menu()
        save_alias.assert_called_once_with(outputs[0], "Desk Speakers")
        set_default.assert_not_called()
        self.assertIn("Renamed output to Desk Speakers", result)

    def test_run_menu_reset_restores_hardware_name(self):
        outputs = [AudioDevice(52, "alsa_output.usb-Logitech_H510.analog-stereo", "output", True)]
        inputs = []
        aliases = {"output": {outputs[0].name: "Desk Speakers"}, "input": {}}
        with patch("settings.audio.list_devices", side_effect=[outputs, inputs, outputs]), patch(
            "settings.audio.load_device_aliases", return_value=aliases
        ), patch("settings.audio._choose_fuzzel_option", return_value="reset:output:52"), patch(
            "settings.audio.set_device_alias"
        ) as save_alias:
            result = run_menu()
        save_alias.assert_called_once_with(outputs[0], None)
        self.assertIn("Restored the hardware name", result)

    def test_status_data_includes_active_input_and_output(self):
        def runner(argv, **kwargs):
            output = SINKS if argv[-1] == "sinks" else SOURCES
            return subprocess.CompletedProcess(argv, 0, stdout=output, stderr="")

        result = status_data(runner=runner)
        self.assertEqual(result["text"], "♫")
        self.assertEqual(result["class"], "audio-ok")
        self.assertIn("Playback:", result["tooltip"])
        self.assertIn("Input:", result["tooltip"])
        self.assertIn("Click to choose", result["tooltip"])
        self.assertNotIn("rename", result["tooltip"].lower())


if __name__ == "__main__":
    unittest.main()
