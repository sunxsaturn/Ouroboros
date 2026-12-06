from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from audio import volume  # noqa: E402


H510_NODE = (
    "alsa_output.usb-XiiSound_Technology_Corporation_"
    "H510-PRO_Wireless_headset-00.analog-stereo"
)


def graph(*, soft_mixer=True, include_sink=True, device_first=True):
    device = {
        "id": 92,
        "type": "PipeWire:Interface:Device",
        "info": {
            "props": {
                "device.name": "alsa_card.usb-XiiSound_Technology_Corporation_H510-PRO_Wireless_headset-00",
                "alsa.components": "USB040b:0897",
                "api.alsa.soft-mixer": soft_mixer,
            }
        },
    }
    sink = {
        "id": 90,
        "type": "PipeWire:Interface:Node",
        "info": {
            "props": {
                "media.class": "Audio/Sink",
                "node.name": H510_NODE,
                "node.description": "H510-PRO Wireless headset Analog Stereo",
                "device.id": "92",
            }
        },
    }
    if not include_sink:
        objects = [device]
    else:
        objects = [device, sink] if device_first else [sink, device]
    return json.dumps(objects)


VOLUME_25 = (
    "Volume: front-left: 16384 /  25% / -36.12 dB, "
    "front-right: 16384 /  25% / -36.12 dB\n"
)


class H510VolumeTests(unittest.TestCase):
    def fake_runner(
        self, *, volume_text=VOLUME_25, soft_mixer=True, include_sink=True, device_first=True
    ):
        calls = []

        def runner(argv, **kwargs):
            calls.append(list(argv))
            if argv == ["pw-dump"]:
                output = graph(
                    soft_mixer=soft_mixer,
                    include_sink=include_sink,
                    device_first=device_first,
                )
            elif argv == ["pactl", "get-sink-volume", H510_NODE]:
                output = volume_text
            else:
                output = ""
            return subprocess.CompletedProcess(argv, 0, stdout=output, stderr="")

        return calls, runner

    def test_physical_acceptance_requires_active_system_and_user_update_timers(self):
        import importlib.util
        from unittest.mock import patch

        path = ROOT / "scripts/ci/host_runtime_acceptance.py"
        spec = importlib.util.spec_from_file_location("ouroboros_runtime_timer_acceptance", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        success = subprocess.CompletedProcess(["systemctl"], 0, stdout="", stderr="")
        with patch.object(module, "command", side_effect=[success, success]) as run:
            module.require_update_timers_active()
        self.assertEqual(
            [call.args[0] for call in run.call_args_list],
            [
                ["systemctl", "--user", "is-active", "--quiet", "arch-hyprland-auto-update-user.timer"],
                ["systemctl", "is-active", "--quiet", "ouroboros-auto-update.timer"],
            ],
        )

    def test_physical_acceptance_fails_when_system_auto_update_timer_is_inactive(self):
        import importlib.util
        from unittest.mock import patch

        path = ROOT / "scripts/ci/host_runtime_acceptance.py"
        spec = importlib.util.spec_from_file_location("ouroboros_runtime_timer_failure", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        success = subprocess.CompletedProcess(["systemctl"], 0, stdout="", stderr="")
        inactive = subprocess.CompletedProcess(["systemctl"], 3, stdout="", stderr="inactive")
        with patch.object(module, "command", side_effect=[success, inactive]):
            with self.assertRaisesRegex(module.AcceptanceError, "system automatic-update timer is not active"):
                module.require_update_timers_active()

    def test_physical_acceptance_diagnostic_reports_only_h510_profile_state(self):
        import importlib.util
        from unittest.mock import patch

        path = ROOT / "scripts/ci/host_runtime_acceptance.py"
        spec = importlib.util.spec_from_file_location("ouroboros_runtime_acceptance", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        listing = subprocess.CompletedProcess(
            ["wpctl", "list", "audio", "devices"], 0,
            stdout=(
                "ID\tNAME\tTYPE\n"
                "47\talsa_card.usb-XiiSound_Technology_Corporation_H510-PRO_Wireless_headset-00\taudio/device\n"
            ),
            stderr="",
        )
        profile = subprocess.CompletedProcess(
            ["wpctl", "get-profile", "47"], 0,
            stdout=(
                "Profiles for device 47 (H510-PRO Wireless headset):\n"
                " * 0 Off [available] prio=0\n"
                "   1 Analog Stereo Output + Mono Input [unknown] prio=6501\n"
            ),
            stderr="",
        )
        with patch.object(module, "command", side_effect=[listing, profile]) as run:
            detail = module.h510_profile_diagnostic()

        self.assertIn("H510-PRO Wireless headset", detail)
        self.assertIn("0 Off [available]", detail)
        self.assertIn("Analog Stereo Output + Mono Input", detail)
        self.assertEqual(
            [call.args[0] for call in run.call_args_list],
            [["wpctl", "list", "audio", "devices"], ["wpctl", "get-profile", "47"]],
        )
        self.assertNotIn("Streams", detail)

    def test_h510_volume_up_changes_only_the_final_software_sink(self):
        calls, runner = self.fake_runner()
        target = volume.run_action("up", runner=runner)
        self.assertEqual(target, "h510")
        self.assertIn(["pactl", "set-sink-volume", H510_NODE, "30%"], calls)
        self.assertEqual(calls.count(["pw-dump"]), 1)
        self.assertFalse(any(call[:2] == ["wpctl", "set-volume"] for call in calls))

    def test_h510_sink_is_found_when_node_precedes_parent_device_in_pw_dump(self):
        calls, runner = self.fake_runner(device_first=False)
        target = volume.run_action("up", runner=runner)

        self.assertEqual(target, "h510")
        self.assertIn(["pactl", "set-sink-volume", H510_NODE, "30%"], calls)
        self.assertFalse(any(call[:2] == ["wpctl", "set-volume"] for call in calls))

    def test_h510_volume_down_clamps_at_zero(self):
        calls, runner = self.fake_runner(
            volume_text=(
                "Volume: front-left: 0 /  0% / -90.00 dB, "
                "front-right: 0 /  0% / -90.00 dB\n"
            )
        )
        volume.run_action("down", runner=runner)
        self.assertIn(["pactl", "set-sink-volume", H510_NODE, "0%"], calls)

    def test_h510_volume_up_clamps_at_one_hundred(self):
        calls, runner = self.fake_runner(
            volume_text=(
                "Volume: front-left: 65536 /  100% / 0.00 dB, "
                "front-right: 65536 /  100% / 0.00 dB\n"
            )
        )
        volume.run_action("up", runner=runner)
        self.assertIn(["pactl", "set-sink-volume", H510_NODE, "100%"], calls)

    def test_h510_mute_targets_the_final_sink(self):
        calls, runner = self.fake_runner()
        volume.run_action("mute", runner=runner)
        self.assertIn(["pactl", "set-sink-mute", H510_NODE, "toggle"], calls)

    def test_h510_without_soft_mixer_fails_closed(self):
        calls, runner = self.fake_runner(soft_mixer=False)
        with self.assertRaisesRegex(volume.VolumeControlError, "software mixer is not active"):
            volume.run_action("up", runner=runner)
        self.assertFalse(any(call[:2] == ["pactl", "set-sink-volume"] for call in calls))
        self.assertFalse(any(call[:2] == ["wpctl", "set-volume"] for call in calls))

    def test_connected_h510_without_playback_sink_does_not_fall_back(self):
        calls, runner = self.fake_runner(include_sink=False)
        with self.assertRaisesRegex(volume.VolumeControlError, "no active analog-stereo"):
            volume.run_action("up", runner=runner)
        self.assertFalse(any(call[:2] == ["wpctl", "set-volume"] for call in calls))

    def test_other_audio_devices_keep_default_sink_behavior(self):
        calls = []

        def runner(argv, **kwargs):
            calls.append(list(argv))
            output = "[]" if argv == ["pw-dump"] else ""
            return subprocess.CompletedProcess(argv, 0, stdout=output, stderr="")

        target = volume.run_action("up", runner=runner)
        self.assertEqual(target, "default")
        self.assertIn(
            ["wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", "5%+"],
            calls,
        )

    def test_wireplumber_rule_is_scoped_to_the_exact_h510_usb_device(self):
        rule = (
            ROOT / "config/wireplumber/51-h510-soft-mixer.conf"
        ).read_text(encoding="utf-8")
        self.assertIn(
            'device.name = "alsa_card.usb-XiiSound_Technology_Corporation_H510-PRO_Wireless_headset-00"',
            rule,
        )
        self.assertIn("api.alsa.soft-mixer = true", rule)

    def test_hyprland_and_settings_keybindings_use_the_same_controller(self):
        hyprland = (ROOT / "config/hyprland/hyprland.lua").read_text(encoding="utf-8")
        keybindings = (ROOT / "scripts/settings/keybindings.py").read_text(encoding="utf-8")
        self.assertIn('local volumeController = (os.getenv("HOME") or "")', hyprland)
        self.assertIn('string.format("%q", volumeController) .. " up"', hyprland)
        self.assertIn('string.format("%q", volumeController) .. " up"', keybindings)
        self.assertIn('string.format("%q", volumeController) .. " down"', keybindings)
        self.assertIn('string.format("%q", volumeController) .. " mute"', keybindings)


if __name__ == "__main__":
    unittest.main()
