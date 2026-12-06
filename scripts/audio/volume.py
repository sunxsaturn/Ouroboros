#!/usr/bin/env python3
"""Keyboard volume controls for the currently selected PipeWire endpoints."""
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
PULSE_VOLUME_PATTERN = re.compile(r"/\s*([0-9]+(?:\.[0-9]+)?)%\s*/")
WPCTL_VOLUME_PATTERN = re.compile(r"^Volume:\s*([0-9]+(?:\.[0-9]+)?)(?:\s+\[([^]]+)\])?$")
ID_PATTERN = re.compile(r"^\s*(\d+)\s*$")
Runner = Callable[..., subprocess.CompletedProcess[str]]


class VolumeControlError(RuntimeError):
    """A safe volume operation could not be completed."""


def run_command(argv: Sequence[str], *, runner: Runner = subprocess.run, timeout: float = 4.0) -> str:
    """Run a fixed argument vector without a shell or inherited stdin."""
    try:
        result = runner(
            list(argv), stdin=subprocess.DEVNULL, capture_output=True, text=True,
            timeout=timeout, check=False, shell=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise VolumeControlError(f"Could not run {argv[0]}: {exc}") from exc
    if result.returncode != 0:
        detail = " ".join((result.stderr or result.stdout or "command failed").split())
        raise VolumeControlError(detail[:240])
    return result.stdout


def parse_wpctl_list(output: str, kind: str) -> list[tuple[int, str, bool]]:
    expected = {"output": "sink", "input": "source"}.get(kind)
    if expected is None:
        raise ValueError("kind must be output or input")
    result: list[tuple[int, str, bool]] = []
    seen: set[int] = set()
    for line in output.splitlines():
        fields = [field.strip() for field in line.split("\t")]
        if len(fields) < 3 or not fields[2].lower().endswith("/" + expected):
            continue
        raw_id = fields[0]
        match = ID_PATTERN.fullmatch(raw_id.lstrip("*").strip())
        if match is None:
            continue
        object_id = int(match.group(1))
        if object_id in seen:
            raise VolumeControlError("WirePlumber returned a duplicate audio endpoint ID.")
        selected = raw_id.startswith("*") or any(field == "*" for field in fields[3:])
        result.append((object_id, fields[1] or f"Audio {expected} {object_id}", selected))
        seen.add(object_id)
    return result


def get_default_endpoint(kind: str, *, runner: Runner = subprocess.run) -> tuple[int, str]:
    command = {"output": "sinks", "input": "sources"}.get(kind)
    if command is None:
        raise ValueError("kind must be output or input")
    rows = parse_wpctl_list(run_command(["wpctl", "list", "audio", command], runner=runner), kind)
    defaults = [(object_id, name) for object_id, name, selected in rows if selected]
    if len(defaults) != 1:
        raise VolumeControlError(
            f"Expected exactly one default {kind} endpoint, found {len(defaults)}. "
            "Choose the desired device in the Waybar audio controls."
        )
    return defaults[0]


def find_verified_h510_sink(default_sink_name: str, *, runner: Runner = subprocess.run) -> str | None:
    """Apply H510 identity checks only when the selected default sink is the H510."""
    if not default_sink_name.startswith(H510_SINK_PREFIX):
        return None
    if not default_sink_name.endswith(".analog-stereo"):
        raise VolumeControlError("The selected H510-PRO sink has an unexpected profile.")
    try:
        objects = json.loads(run_command(["pw-dump"], runner=runner, timeout=8.0))
    except json.JSONDecodeError as exc:
        raise VolumeControlError("PipeWire returned invalid graph data.") from exc
    if not isinstance(objects, list):
        raise VolumeControlError("PipeWire returned an unexpected graph structure.")
    devices: dict[int, dict[str, object]] = {}
    selected_nodes: list[dict[str, object]] = []
    for item in objects:
        if not isinstance(item, dict):
            continue
        info = item.get("info")
        props = info.get("props") if isinstance(info, dict) else None
        if not isinstance(props, dict):
            continue
        if item.get("type") == "PipeWire:Interface:Device":
            object_id = item.get("id")
            if isinstance(object_id, int) and not isinstance(object_id, bool):
                devices[object_id] = props
        elif item.get("type") == "PipeWire:Interface:Node" and props.get("media.class") == "Audio/Sink":
            if props.get("node.name") == default_sink_name:
                selected_nodes.append(props)
    if len(selected_nodes) != 1:
        raise VolumeControlError("The selected H510-PRO sink could not be matched to exactly one PipeWire node.")
    try:
        device_id = int(selected_nodes[0].get("device.id"))
    except (TypeError, ValueError) as exc:
        raise VolumeControlError("The selected H510-PRO sink has no valid parent device.") from exc
    parent = devices.get(device_id)
    if parent is None or parent.get("alsa.components") != H510_COMPONENTS:
        raise VolumeControlError("The selected sink's H510 USB identity could not be verified.")
    if parent.get("api.alsa.soft-mixer") not in (True, "true"):
        raise VolumeControlError(
            "H510-PRO is selected, but its WirePlumber software mixer is not active; "
            "refusing to change its unreliable hardware mixer."
        )
    return default_sink_name


def _get_h510_percent(sink: str, *, runner: Runner = subprocess.run) -> int:
    values = PULSE_VOLUME_PATTERN.findall(run_command(["pactl", "get-sink-volume", sink], runner=runner))
    if not values:
        raise VolumeControlError("PulseAudio compatibility returned an unreadable H510 volume.")
    return round(float(values[0]))


def _h510_muted(sink: str, *, runner: Runner = subprocess.run) -> bool:
    output = run_command(["pactl", "get-sink-mute", sink], runner=runner).strip().lower()
    match = re.fullmatch(r"mute:\s*(yes|no)", output)
    if match is None:
        raise VolumeControlError("PulseAudio compatibility returned an unreadable H510 mute state.")
    return match.group(1) == "yes"


def _adjust_h510(sink: str, action: str, *, runner: Runner = subprocess.run) -> None:
    if action == "mute":
        target = "no" if _h510_muted(sink, runner=runner) else "yes"
        run_command(["pactl", "set-sink-mute", sink, target], runner=runner)
        if _h510_muted(sink, runner=runner) != (target == "yes"):
            raise VolumeControlError("PulseAudio did not confirm the H510 mute change.")
        return
    current = _get_h510_percent(sink, runner=runner)
    target = max(0, min(100, current + (5 if action == "up" else -5)))
    run_command(["pactl", "set-sink-volume", sink, f"{target}%"], runner=runner)
    if abs(_get_h510_percent(sink, runner=runner) - target) > 1:
        raise VolumeControlError("PulseAudio did not confirm the H510 volume change.")


def _query_endpoint(object_id: int, *, runner: Runner = subprocess.run) -> tuple[float, bool]:
    if isinstance(object_id, bool) or not isinstance(object_id, int) or object_id <= 0:
        raise ValueError("Invalid PipeWire endpoint ID.")
    output = run_command(["wpctl", "get-volume", str(object_id)], runner=runner).strip()
    match = WPCTL_VOLUME_PATTERN.fullmatch(output)
    if match is None:
        raise VolumeControlError("WirePlumber returned an unreadable endpoint volume.")
    value = float(match.group(1))
    if not 0.0 <= value <= 1.5:
        raise VolumeControlError("WirePlumber returned a volume outside the supported range.")
    return value, "MUTED" in (match.group(2) or "").upper()


def _adjust_endpoint(object_id: int, action: str, *, runner: Runner = subprocess.run) -> None:
    current, muted = _query_endpoint(object_id, runner=runner)
    if action == "mute":
        target_muted = not muted
        run_command(["wpctl", "set-mute", str(object_id), "1" if target_muted else "0"], runner=runner)
        _volume, confirmed = _query_endpoint(object_id, runner=runner)
        if confirmed != target_muted:
            raise VolumeControlError("WirePlumber did not confirm the requested mute state.")
        return
    target = round(min(1.0, max(0.0, min(current, 1.0) + (0.05 if action == "up" else -0.05))), 2)
    run_command(["wpctl", "set-volume", str(object_id), f"{target:.2f}"], runner=runner)
    actual, _muted = _query_endpoint(object_id, runner=runner)
    if abs(actual - target) > 0.025:
        raise VolumeControlError("WirePlumber did not confirm the requested volume.")


def run_action(action: str, *, runner: Runner = subprocess.run) -> str:
    if action not in {"up", "down", "mute"}:
        raise ValueError("action must be up, down or mute")
    object_id, name = get_default_endpoint("output", runner=runner)
    selected_h510 = find_verified_h510_sink(name, runner=runner)
    if selected_h510 is not None:
        _adjust_h510(selected_h510, action, runner=runner)
        return "h510"
    _adjust_endpoint(object_id, action, runner=runner)
    return "default-output"


def run_microphone_action(action: str, *, runner: Runner = subprocess.run) -> str:
    if action not in {"up", "down", "mute"}:
        raise ValueError("action must be up, down or mute")
    object_id, _name = get_default_endpoint("input", runner=runner)
    _adjust_endpoint(object_id, action, runner=runner)
    return "default-input"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("up", "down", "mute", "mic-up", "mic-down", "mic-mute"))
    args = parser.parse_args(argv)
    try:
        if args.action.startswith("mic-"):
            run_microphone_action(args.action[4:])
        else:
            run_action(args.action)
    except (VolumeControlError, ValueError) as exc:
        print(f"Ouroboros volume control: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
