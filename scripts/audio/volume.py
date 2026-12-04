#!/usr/bin/env python3
"""Safe volume hotkeys with a verified H510-PRO final-output path.

The H510's USB mixer has a faulty hardware volume control. We only adjust its
physical PipeWire sink when both the exact USB identity and WirePlumber's
api.alsa.soft-mixer=true property are confirmed. If the H510 is absent, the
normal default PipeWire sink remains the volume target. If the H510 is present
but the safety property is missing, the command fails closed.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from typing import Callable, Sequence

H510_COMPONENTS = "USB040b:0897"
H510_SINK_PREFIX = (
    "alsa_output.usb-XiiSound_Technology_Corporation_"
    "H510-PRO_Wireless_headset-"
)
VOLUME_PATTERN = re.compile(r"/\s*([0-9]+(?:\.[0-9]+)?)%\s*/")
NODE_PATTERN = re.compile(r'^\s*node\.name = "([^"]+)"$', re.MULTILINE)
DEVICE_ID_PATTERN = re.compile(r'^\s*device\.id = "([0-9]+)"$', re.MULTILINE)
COMPONENTS_PATTERN = re.compile(r'^\s*alsa\.components = "([^"]+)"$', re.MULTILINE)
SOFT_MIXER_PATTERN = re.compile(r'^\s*api\.alsa\.soft-mixer = "(true|false)"$', re.MULTILINE)

Runner = Callable[..., subprocess.CompletedProcess[str]]


class VolumeControlError(RuntimeError):
    """A safe volume operation could not be completed."""


def run_command(
    argv: Sequence[str],
    *,
    runner: Runner = subprocess.run,
    timeout: float = 4.0,
) -> str:
    """Run one fixed argument vector without a shell or inherited stdin."""
    try:
        result = runner(
            list(argv),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            shell=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise VolumeControlError(f"Could not run {argv[0]}: {exc}") from exc
    if result.returncode != 0:
        detail = " ".join((result.stderr or result.stdout or "command failed").split())
        raise VolumeControlError(detail[:240])
    return result.stdout


def find_verified_h510_sink(*, runner: Runner = subprocess.run) -> str | None:
    """Return the H510 sink name only when USB identity and soft mixer match."""
    listing = run_command(["wpctl", "list", "audio", "sinks"], runner=runner)
    candidates: list[str] = []

    for line in listing.splitlines():
        fields = [field.strip() for field in line.split("\t")]
        if len(fields) < 3 or not fields[2].lower().endswith("/sink"):
            continue
        raw_id = fields[0].lstrip("*").strip()
        if not raw_id.isdigit():
            continue

        sink_info = run_command(["wpctl", "inspect", raw_id], runner=runner)
        node_match = NODE_PATTERN.search(sink_info)
        if node_match is None:
            if "h510-pro wireless headset" in fields[1].casefold():
                raise VolumeControlError("The H510-labelled sink has no verifiable PipeWire node name.")
            continue
        node_name = node_match.group(1)
        label_matches_h510 = "h510-pro wireless headset" in fields[1].casefold()
        node_matches_h510 = node_name.startswith(H510_SINK_PREFIX)
        if not label_matches_h510 and not node_matches_h510:
            continue
        if not node_matches_h510 or not node_name.endswith(".analog-stereo"):
            raise VolumeControlError(
                "An H510-labelled sink has an unexpected node name; refusing to modify an unverified mixer."
            )

        device_match = DEVICE_ID_PATTERN.search(sink_info)
        if device_match is None:
            raise VolumeControlError("The H510 sink did not expose its parent hardware device.")
        device_info = run_command(
            ["wpctl", "inspect", device_match.group(1)],
            runner=runner,
        )
        components = COMPONENTS_PATTERN.search(device_info)
        if components is None or components.group(1) != H510_COMPONENTS:
            raise VolumeControlError(
                "The H510 sink name matched, but its USB identity could not be verified."
            )
        soft_mixer = SOFT_MIXER_PATTERN.search(device_info)
        if soft_mixer is None or soft_mixer.group(1) != "true":
            raise VolumeControlError(
                "H510-PRO detected, but WirePlumber's software mixer is not active; "
                "refusing to alter its unreliable hardware volume control."
            )
        candidates.append(node_name)

    if len(candidates) > 1:
        raise VolumeControlError(
            "More than one matching H510-PRO playback sink is present; refusing an ambiguous volume change."
        )
    return candidates[0] if candidates else None


def _get_sink_percent(sink_name: str, *, runner: Runner = subprocess.run) -> int:
    output = run_command(["pactl", "get-sink-volume", sink_name], runner=runner)
    values = VOLUME_PATTERN.findall(output)
    if not values:
        raise VolumeControlError("PulseAudio compatibility returned an unreadable H510 volume.")
    return round(float(values[0]))


def _adjust_h510(sink_name: str, action: str, *, runner: Runner = subprocess.run) -> None:
    if action == "mute":
        run_command(["pactl", "set-sink-mute", sink_name, "toggle"], runner=runner)
        return

    current = _get_sink_percent(sink_name, runner=runner)
    delta = 5 if action == "up" else -5
    target = max(0, min(100, current + delta))
    run_command(
        ["pactl", "set-sink-volume", sink_name, f"{target}%"],
        runner=runner,
    )


def _adjust_default(action: str, *, runner: Runner = subprocess.run) -> None:
    """Keep ordinary non-H510 hardware on the existing default-sink behavior."""
    commands = {
        "up": ["wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", "5%+"],
        "down": ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "5%-"],
        "mute": ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"],
    }
    run_command(commands[action], runner=runner)


def run_action(action: str, *, runner: Runner = subprocess.run) -> str:
    """Apply up/down/mute to the verified H510 final sink or the normal default sink."""
    if action not in {"up", "down", "mute"}:
        raise ValueError("action must be up, down or mute")
    sink_name = find_verified_h510_sink(runner=runner)
    if sink_name is None:
        _adjust_default(action, runner=runner)
        return "default"
    _adjust_h510(sink_name, action, runner=runner)
    return "h510"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("up", "down", "mute"))
    args = parser.parse_args(argv)
    try:
        run_action(args.action)
    except (VolumeControlError, ValueError) as exc:
        print(f"Ouroboros volume control: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
