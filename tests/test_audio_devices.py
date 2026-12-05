from pathlib import Path
import json
import sys
import subprocess
import unittest
import os
import tempfile
from unittest.mock import ANY, patch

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
    parse_pipewire_audio_graph,
    parse_wpctl_devices,
    parse_wpctl_profiles,
    list_hardware_devices,
    set_device_profile,
    load_preferred_audio_profiles,
    get_device_volume,
    set_device_volume,
    set_device_muted,
    adjust_default_volume,
    run_volume_menu,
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


class AudioHardwareProfileTests(unittest.TestCase):
    DEVICE_LIST = (
        "ID\tNAME\tTYPE\n"
        "47\talsa_card.usb-XiiSound_H510-PRO\taudio/device\n"
    )
    PROFILES_ACTIVE = (
        "Profiles for device 47 (H510-PRO Wireless headset):\n"
        "   0  Off [available]  prio=0\n"
        " * 1  Analog Stereo Output + Mono Input [unknown]  prio=6501\n"
        "   2  Analog Stereo Output [unknown]  prio=6500\n"
    )
    PROFILES_OFF = (
        "Profiles for device 47 (H510-PRO Wireless headset):\n"
        " * 0  Off [available]  prio=0\n"
        "   1  Analog Stereo Output + Mono Input [unknown]  prio=6501\n"
        "   2  Analog Stereo Output [unknown]  prio=6500\n"
    )
    PROFILES_UNAVAILABLE = (
        "Profiles for device 47 (H510-PRO Wireless headset):\n"
        "   0  Off [available]  prio=0\n"
        " * 1  Analog Stereo Output + Mono Input [unknown]  prio=6501\n"
        "   2  Analog Stereo Output [unavailable]  prio=6500\n"
    )
    GRAPH = json.dumps([
        {
            "id": 47,
            "type": "PipeWire:Interface:Device",
            "info": {"props": {
                "device.name": "alsa_card.usb-XiiSound_H510-PRO",
                "device.description": "H510-PRO Wireless headset",
            }},
        },
        {
            "id": 56,
            "type": "PipeWire:Interface:Node",
            "info": {"props": {
                "media.class": "Audio/Sink",
                "node.name": "alsa_output.usb-XiiSound_H510-PRO.analog-stereo",
                "node.description": "H510-PRO Wireless headset Analog Stereo",
                "device.id": "47",
            }},
        },
        {
            "id": 57,
            "type": "PipeWire:Interface:Node",
            "info": {"props": {
                "media.class": "Audio/Source",
                "node.name": "alsa_input.usb-XiiSound_H510-PRO.mono",
                "node.description": "H510-PRO Wireless headset Mono",
                "device.id": 47,
            }},
        },
    ])

    def test_wpctl_device_and_profile_parsers_recognize_off_and_unknown(self):
        devices = parse_wpctl_devices(self.DEVICE_LIST)
        profiles = parse_wpctl_profiles(self.PROFILES_ACTIVE)
        self.assertEqual(devices, [(47, "alsa_card.usb-XiiSound_H510-PRO")])
        self.assertEqual(profiles[1].index, 1)
        self.assertEqual(profiles[1].availability, "unknown")
        self.assertTrue(profiles[1].is_active)
        self.assertEqual(profiles[0].index, 0)
        self.assertEqual(profiles[0].name, "Off")

    def test_pipewire_labels_match_qpwgraph_description_and_app_prefix_rules(self):
        hardware, nodes, by_device = parse_pipewire_audio_graph(self.GRAPH)
        self.assertEqual(hardware[47][1], "H510-PRO Wireless headset")
        self.assertEqual(
            nodes["alsa_output.usb-XiiSound_H510-PRO.analog-stereo"][0],
            "H510-PRO Wireless headset Analog Stereo",
        )
        self.assertEqual(
            by_device[47],
            ("H510-PRO Wireless headset Analog Stereo", "H510-PRO Wireless headset Mono"),
        )

    def test_hardware_listing_groups_qpwgraph_endpoints_under_one_profiled_card(self):
        def runner(argv, **kwargs):
            if argv[:4] == ["wpctl", "list", "audio", "devices"]:
                output = self.DEVICE_LIST
            elif argv == ["pw-dump"]:
                output = self.GRAPH
            elif argv == ["wpctl", "get-profile", "47"]:
                output = self.PROFILES_ACTIVE
            else:
                raise AssertionError(f"Unexpected command: {argv}")
            return subprocess.CompletedProcess(argv, 0, stdout=output, stderr="")

        devices = list_hardware_devices(runner=runner)
        self.assertEqual(len(devices), 1)
        self.assertEqual(devices[0].display_name, (
            "H510-PRO Wireless headset Analog Stereo · H510-PRO Wireless headset Mono"
        ))
        self.assertTrue(devices[0].is_enabled)

    def test_disabling_a_card_remembers_profile_and_confirms_off(self):
        calls = []
        current_off = False

        def runner(argv, **kwargs):
            nonlocal current_off
            calls.append(argv)
            if argv[:4] == ["wpctl", "list", "audio", "devices"]:
                output = self.DEVICE_LIST
            elif argv == ["wpctl", "get-profile", "47"]:
                output = self.PROFILES_OFF if current_off else self.PROFILES_ACTIVE
            elif argv == ["wpctl", "set-profile", "47", "0"]:
                current_off = True
                output = ""
            else:
                raise AssertionError(f"Unexpected command: {argv}")
            return subprocess.CompletedProcess(argv, 0, stdout=output, stderr="")

        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary)
            with patch("settings.audio.Path.home", return_value=home), patch.dict(
                os.environ, {"XDG_CONFIG_HOME": str(home / ".config")}
            ):
                set_device_profile(
                    47, 0, expected_name="alsa_card.usb-XiiSound_H510-PRO", runner=runner
                )
                self.assertEqual(
                    load_preferred_audio_profiles()["alsa_card.usb-XiiSound_H510-PRO"], 1
                )
                saved = home / ".config/arch-hyprland-desktop/audio-device-profiles.json"
                self.assertEqual(saved.stat().st_mode & 0o777, 0o600)
        self.assertIn(["wpctl", "set-profile", "47", "0"], calls)

    def test_stale_device_identity_and_unavailable_profile_are_rejected(self):
        calls = []

        def runner(argv, **kwargs):
            calls.append(argv)
            if argv[:4] == ["wpctl", "list", "audio", "devices"]:
                output = self.DEVICE_LIST
            elif argv == ["wpctl", "get-profile", "47"]:
                output = self.PROFILES_UNAVAILABLE
            else:
                output = ""
            return subprocess.CompletedProcess(argv, 0, stdout=output, stderr="")

        with self.assertRaises(AudioControlError):
            set_device_profile(47, 0, expected_name="different-card", runner=runner)
        with self.assertRaises(AudioControlError):
            set_device_profile(
                47, 2, expected_name="alsa_card.usb-XiiSound_H510-PRO", runner=runner
            )
        self.assertFalse(any(call[:2] == ["wpctl", "set-profile"] for call in calls))

    def test_enabling_restores_a_persisted_non_off_profile(self):
        calls = []
        current_off = True

        def runner(argv, **kwargs):
            nonlocal current_off
            calls.append(argv)
            if argv[:4] == ["wpctl", "list", "audio", "devices"]:
                output = self.DEVICE_LIST
            elif argv == ["wpctl", "get-profile", "47"]:
                output = self.PROFILES_OFF if current_off else self.PROFILES_ACTIVE
            elif argv == ["wpctl", "set-profile", "47", "1"]:
                current_off = False
                output = ""
            else:
                raise AssertionError(f"Unexpected command: {argv}")
            return subprocess.CompletedProcess(argv, 0, stdout=output, stderr="")

        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary)
            with patch("settings.audio.Path.home", return_value=home), patch.dict(
                os.environ, {"XDG_CONFIG_HOME": str(home / ".config")}
            ):
                from settings.audio import remember_audio_profile
                remember_audio_profile("alsa_card.usb-XiiSound_H510-PRO", 1)
                set_device_profile(
                    47, 1, expected_name="alsa_card.usb-XiiSound_H510-PRO", runner=runner
                )
                self.assertEqual(
                    load_preferred_audio_profiles()["alsa_card.usb-XiiSound_H510-PRO"], 1
                )
        self.assertIn(["wpctl", "set-profile", "47", "1"], calls)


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

    def test_run_menu_uses_qpwgraph_names_instead_of_saved_friendly_aliases(self):
        outputs = [AudioDevice(
            52, "alsa_output.usb-Logitech_H510.analog-stereo", "output", True,
            "H510-PRO Wireless headset Analog Stereo",
        )]
        inputs = [AudioDevice(
            53, "alsa_input.usb-Logitech_H510.mono-fallback", "input", True,
            "H510-PRO Wireless headset Mono",
        )]
        aliases = {"output": {outputs[0].name: "Desk Speakers"}, "input": {inputs[0].name: "Studio Mic"}}
        with patch("settings.audio.list_devices", side_effect=[outputs, inputs, outputs]), patch(
            "settings.audio.load_device_aliases", return_value=aliases
        ), patch("settings.audio._choose_fuzzel", return_value=52) as dropdown, patch(
            "settings.audio.set_default_device"
        ):
            run_menu()
        labels = [label for label, _device_id in dropdown.call_args.args[0]]
        self.assertTrue(any("H510-PRO Wireless headset Analog Stereo" in label for label in labels))
        self.assertTrue(any("H510-PRO Wireless headset Mono" in label for label in labels))
        self.assertFalse(any("Desk Speakers" in label or "Studio Mic" in label for label in labels))
        self.assertFalse(any(label.startswith("RENAME") for label in labels))

    def test_aliases_persist_with_private_permissions_and_use_stable_device_names(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary)
            device = AudioDevice(
                52, "alsa_output.usb-Logitech_H510.analog-stereo", "output", True,
                "H510-PRO Wireless headset Analog Stereo",
            )
            with patch("settings.audio.Path.home", return_value=home), patch.dict(
                os.environ, {"XDG_CONFIG_HOME": str(home / ".config")}
            ):
                set_device_alias(device, "Desk Speakers")
                self.assertEqual(display_device_name(device), "H510-PRO Wireless headset Analog Stereo")
                self.assertEqual(load_device_aliases()["output"][device.name], "Desk Speakers")
                saved = home / ".config/arch-hyprland-desktop/audio-device-aliases.json"
                self.assertEqual(saved.stat().st_mode & 0o777, 0o600)
                set_device_alias(device, None)
                self.assertEqual(display_device_name(device), "H510-PRO Wireless headset Analog Stereo")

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

    def test_status_data_includes_active_input_and_output(self):
        def runner(argv, **kwargs):
            output = SINKS if argv[-1] == "sinks" else SOURCES
            return subprocess.CompletedProcess(argv, 0, stdout=output, stderr="")

        result = status_data(runner=runner)
        self.assertEqual(result["text"], "♫")
        self.assertEqual(result["class"], "audio-ok")
        self.assertIn("Playback:", result["tooltip"])
        self.assertIn("Input:", result["tooltip"])
        self.assertIn("Click to choose output/input", result["tooltip"])
        self.assertNotIn("rename", result["tooltip"].lower())


class AudioVolumeControlTests(unittest.TestCase):
    def make_runner(self, volume=0.65, muted=False):
        state = {"volume": volume, "muted": muted}
        calls = []
        def runner(argv, **kwargs):
            calls.append(argv)
            if argv == ["wpctl", "list", "audio", "sinks"]:
                output = SINKS
            elif argv == ["wpctl", "list", "audio", "sources"]:
                output = SOURCES
            elif argv == ["pw-dump"]:
                output = "[]"
            elif argv == ["wpctl", "get-volume", "52"]:
                output = f"Volume: {state['volume']:.2f}" + (" [MUTED]" if state["muted"] else "")
            elif len(argv) == 4 and argv[:2] == ["wpctl", "set-volume"] and argv[2] == "52":
                state["volume"] = float(argv[3])
                output = ""
            elif argv == ["wpctl", "set-mute", "52", "1"]:
                state["muted"] = True
                output = ""
            elif argv == ["wpctl", "set-mute", "52", "0"]:
                state["muted"] = False
                output = ""
            else:
                raise AssertionError(f"Unexpected command: {argv}")
            return subprocess.CompletedProcess(argv, 0, stdout=output, stderr="")
        return runner, state, calls

    def test_reads_volume_for_a_currently_enumerated_output(self):
        runner, _state, _calls = self.make_runner()
        self.assertEqual(get_device_volume("output", 52, runner=runner), (0.65, False))

    def test_sets_volume_and_verifies_the_readback(self):
        runner, state, calls = self.make_runner()
        self.assertEqual(set_device_volume("output", 52, 0.50, runner=runner), 0.50)
        self.assertEqual(state["volume"], 0.50)
        self.assertIn(["wpctl", "set-volume", "52", "0.50"], calls)

    def test_rejects_volume_boost_and_non_numeric_values(self):
        runner, _state, _calls = self.make_runner()
        for value in (1.01, -0.01, True, "50%"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    set_device_volume("output", 52, value, runner=runner)

    def test_set_mute_verifies_pipewire_state(self):
        runner, state, calls = self.make_runner()
        self.assertTrue(set_device_muted("output", 52, True, runner=runner))
        self.assertTrue(state["muted"])
        self.assertIn(["wpctl", "set-mute", "52", "1"], calls)

    def test_adjust_default_volume_is_bounded_to_one_hundred_percent(self):
        runner, state, calls = self.make_runner(volume=0.98)
        self.assertEqual(adjust_default_volume(0.05, runner=runner), 1.0)
        self.assertEqual(state["volume"], 1.0)
        self.assertIn(["wpctl", "set-volume", "52", "1.00"], calls)


    def test_waybar_volume_command_opens_the_continuous_slider(self):
        from settings import audio
        with patch.object(audio, "run_volume_slider") as open_slider:
            self.assertEqual(audio.main(["--volume"]), 0)
        open_slider.assert_called_once_with()

    def test_waybar_volume_menu_selects_a_specific_output_and_level(self):
        from settings import audio
        output_device = audio.parse_wpctl_list(SINKS, "output")[0]
        input_device = audio.parse_wpctl_list(SOURCES, "input")[0]
        with patch.object(audio, "list_devices", side_effect=[[output_device], [input_device]]), \
             patch.object(audio, "get_device_volume", side_effect=[(0.65, False), (0.72, True), (0.65, False)]), \
             patch.object(audio, "_choose_fuzzel", return_value=52) as choose_device, \
             patch.object(audio, "_choose_fuzzel_option", return_value="Set 80%") as choose_level, \
             patch.object(audio, "set_device_volume", return_value=0.80) as set_volume, \
             patch.object(audio, "display_device_name", return_value="Desktop speakers"):
            result = run_volume_menu()
        self.assertIn("80%", result)
        choose_device.assert_called_once()
        choose_level.assert_called_once()
        set_volume.assert_called_once_with("output", 52, 0.80, runner=ANY)

if __name__ == "__main__":
    unittest.main()
