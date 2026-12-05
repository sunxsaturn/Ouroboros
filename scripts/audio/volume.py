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
import json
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
    """Find the H510 sink with one PipeWire graph query and verify its parent device."""
    output = run_command(["pw-dump"], runner=runner, timeout=8.0)
    try:
        objects = json.loads(output)
    except json.JSONDecodeError as exc:
        raise VolumeControlError("PipeWire returned invalid graph data.") from exc
    if not isinstance(objects, list):
        raise VolumeControlError("PipeWire returned an unexpected graph structure.")

    devices: dict[int, dict[str, object]] = {}
    h510_device_ids: set[int] = set()
    sink_nodes: list[tuple[str, int]] = []

    # PipeWire does not promise parent devices will precede their nodes in pw-dump.
    # Build the complete device index first, then resolve sink parent IDs.
    for item in objects:
        if not isinstance(item, dict):
            continue
        info = item.get("info")
        props = info.get("props") if isinstance(info, dict) else None
        if not isinstance(props, dict) or item.get("type") != "PipeWire:Interface:Device":
            continue
        object_id = item.get("id")
        if not isinstance(object_id, int) or isinstance(object_id, bool):
            continue
        devices[object_id] = props
        if props.get("alsa.components") == H510_COMPONENTS:
            h510_device_ids.add(object_id)

    for item in objects:
        if not isinstance(item, dict):
            continue
        info = item.get("info")
        props = info.get("props") if isinstance(info, dict) else None
        if not isinstance(props, dict) or item.get("type") != "PipeWire:Interface:Node":
            continue
        if props.get("media.class") != "Audio/Sink":
            continue

        node_name = str(props.get("node.name") or "")
        description = str(props.get("node.description") or props.get("node.nick") or "")
        matches_h510 = (
            node_name.startswith(H510_SINK_PREFIX)
            or "h510-pro wireless headset" in description.casefold()
        )
        if not matches_h510:
            continue
        if not node_name.startswith(H510_SINK_PREFIX) or not node_name.endswith(".analog-stereo"):
            raise VolumeControlError(
                "An H510-labelled sink has an unexpected PipeWire node name; "
                "refusing to modify an unverified mixer."
            )

        device_id_raw = props.get("device.id")
        try:
            device_id = int(device_id_raw)
        except (TypeError, ValueError) as exc:
            raise VolumeControlError(
                "The H510 sink did not expose a valid parent hardware device."
            ) from exc
        parent = devices.get(device_id)
        if parent is None or parent.get("alsa.components") != H510_COMPONENTS:
            raise VolumeControlError(
                "The H510 sink name matched, but its USB identity could not be verified."
            )
        soft_mixer = parent.get("api.alsa.soft-mixer")
        if soft_mixer not in (True, "true"):
            raise VolumeControlError(
                "H510-PRO detected, but WirePlumber's software mixer is not active; "
                "refusing to alter its unreliable hardware volume control."
            )
        sink_nodes.append((node_name, device_id))

    if len(sink_nodes) > 1:
        raise VolumeControlError(
            "More than one matching H510-PRO playback sink is present; refusing an ambiguous volume change."
        )
    if sink_nodes:
        return sink_nodes[0][0]
    if h510_device_ids:
        raise VolumeControlError(
            "H510-PRO is connected but has no active analog-stereo playback sink; "
            "refusing to adjust another device's volume."
        )
    return None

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
