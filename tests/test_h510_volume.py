from __future__ import annotations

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
SINK_LIST = (
    "ID\tNAME\tTYPE\tDEFAULT\n"
    "90\tH510-PRO Wireless headset Analog Stereo\tAudio/Sink\t\n"
)
SINK_INSPECT = (
    "id 90, type PipeWire:Interface:Node\n"
    '    device.id = "92"\n'
    f'    node.name = "{H510_NODE}"\n'
)
DEVICE_INSPECT = (
    "id 92, type PipeWire:Interface:Device\n"
    '    alsa.components = "USB040b:0897"\n'
    '    api.alsa.soft-mixer = "true"\n'
)
VOLUME_25 = (
    "Volume: front-left: 16384 /  25% / -36.12 dB, "
    "front-right: 16384 /  25% / -36.12 dB\n"
)


class H510VolumeTests(unittest.TestCase):
    def fake_runner(self, *, volume_text=VOLUME_25, soft_mixer=True):
        calls = []

        def runner(argv, **kwargs):
            calls.append(list(argv))
            if argv == ["wpctl", "list", "audio", "sinks"]:
                output = SINK_LIST
            elif argv == ["wpctl", "inspect", "90"]:
                output = SINK_INSPECT
            elif argv == ["wpctl", "inspect", "92"]:
                state = "true" if soft_mixer else "false"
                output = DEVICE_INSPECT.replace(
                    'api.alsa.soft-mixer = "true"',
                    f'api.alsa.soft-mixer = "{state}"',
                )
            elif argv == ["pactl", "get-sink-volume", H510_NODE]:
                output = volume_text
            else:
                output = ""
            return subprocess.CompletedProcess(argv, 0, stdout=output, stderr="")

        return calls, runner

    def test_h510_volume_up_changes_only_the_final_software_sink(self):
        calls, runner = self.fake_runner()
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

    def test_other_audio_devices_keep_default_sink_behavior(self):
        calls = []

        def runner(argv, **kwargs):
            calls.append(list(argv))
            output = (
                "ID\tNAME\tTYPE\tDEFAULT\n"
                "55\tUSB Audio Analog Stereo\tAudio/Sink\t*\n"
                if argv == ["wpctl", "list", "audio", "sinks"] else ""
            )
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
