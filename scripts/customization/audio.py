#!/usr/bin/env python3
"""Waybar audio device status and safe PipeWire/WirePlumber default switching."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import re
import shutil
import subprocess
import sys
from typing import Callable, Sequence


@dataclass(frozen=True)
class AudioDevice:
    object_id: int
    name: str
    kind: str
    is_default: bool = False


Runner = Callable[..., subprocess.CompletedProcess[str]]
_ID_PATTERN = re.compile(r"^\s*(\d+)\s*$")
_SUFFIX_ID = re.compile(r"\(#(\d+)\)$")


class AudioControlError(RuntimeError):
    """A PipeWire device query or selection failed."""


def run_command(
    argv: Sequence[str],
    *,
    input_text: str | None = None,
    timeout: float = 4.0,
    runner: Runner = subprocess.run,
) -> str:
    try:
        result = runner(
            list(argv),
            input=input_text,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AudioControlError(f"Could not run {argv[0]}: {exc}") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "command failed").strip()
        raise AudioControlError(detail[:400])
    return result.stdout


def parse_wpctl_list(output: str, kind: str) -> list[AudioDevice]:
    """Parse the tab-separated output from wpctl's machine-readable device list."""
    expected = {"output": "sink", "input": "source"}.get(kind)
    if expected is None:
        raise ValueError("kind must be 'output' or 'input'")

    devices: list[AudioDevice] = []
    seen: set[int] = set()
    for line in output.splitlines():
        if not line.strip():
            continue
        fields = [field.strip() for field in line.split("\t")]
        if len(fields) < 3:
            continue
        raw_id = fields[0].lstrip("*").strip()
        id_match = _ID_PATTERN.fullmatch(raw_id)
        if not id_match:
            continue
        object_id = int(id_match.group(1))
        if object_id in seen:
            continue
        object_type = fields[2].lower()
        if not object_type.endswith("/" + expected):
            continue
        name = fields[1].strip() or f"Audio {expected} {object_id}"
        is_default = any(field == "*" for field in fields[3:]) or fields[0].startswith("*")
        devices.append(AudioDevice(object_id, name, kind, is_default))
        seen.add(object_id)
    return devices


def list_devices(kind: str, runner: Runner = subprocess.run) -> list[AudioDevice]:
    """Return currently available playback outputs or capture inputs."""
    wpctl_kind = {"output": "sinks", "input": "sources"}.get(kind)
    if wpctl_kind is None:
        raise ValueError("kind must be 'output' or 'input'")
    output = run_command(["wpctl", "list", "audio", wpctl_kind], runner=runner)
    return parse_wpctl_list(output, kind)


def set_default_device(
    kind: str,
    object_id: int,
    *,
    runner: Runner = subprocess.run,
) -> None:
    """Select a currently enumerated device; reject stale or invalid IDs."""
    if kind not in {"output", "input"} or isinstance(object_id, bool) or object_id <= 0:
        raise ValueError("Invalid audio device selection")
    available = list_devices(kind, runner=runner)
    if not any(device.object_id == object_id for device in available):
        raise AudioControlError("That audio device is no longer available. Refresh and try again.")
    run_command(["wpctl", "set-default", str(object_id)], runner=runner)
    refreshed = list_devices(kind, runner=runner)
    if not any(device.object_id == object_id and device.is_default for device in refreshed):
        raise AudioControlError("WirePlumber did not confirm the requested default device.")


def _short_name(name: str, limit: int = 26) -> str:
    cleaned = name.replace("alsa_output.", "").replace("alsa_input.", "")
    cleaned = cleaned.replace("_", " ").strip()
    if len(cleaned) > limit:
        return cleaned[: limit - 1].rstrip() + "…"
    return cleaned


def status_data(runner: Runner = subprocess.run) -> dict[str, str]:
    try:
        outputs = list_devices("output", runner=runner)
        inputs = list_devices("input", runner=runner)
        default_output = next((d for d in outputs if d.is_default), None)
        default_input = next((d for d in inputs if d.is_default), None)
        output_name = _short_name(default_output.name) if default_output else "none"
        input_name = _short_name(default_input.name) if default_input else "none"
        tooltip = (
            f"Playback: {default_output.name if default_output else 'No default output'}\n"
            f"Input: {default_input.name if default_input else 'No default input'}\n"
            "Click to switch an audio device"
        )
        return {
            "text": f"OUT {output_name}  ·  IN {input_name}",
            "tooltip": tooltip,
            "class": "audio-ok" if default_output and default_input else "audio-warning",
        }
    except (AudioControlError, ValueError) as exc:
        return {
            "text": "AUDIO unavailable",
            "tooltip": f"PipeWire/WirePlumber status unavailable: {exc}",
            "class": "audio-error",
        }


def _choose_fuzzel(
    choices: list[tuple[str, int]],
    prompt: str,
    runner: Runner = subprocess.run,
) -> int | None:
    if not choices:
        raise AudioControlError("No devices of this type are currently available.")
    labels = [f"{label}  (#{object_id})" for label, object_id in choices]
    try:
        result = runner(
            ["fuzzel", "--dmenu", "--prompt", prompt],
            input="\n".join(labels) + "\n",
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AudioControlError(f"Could not open the audio device menu: {exc}") from exc
    if result.returncode != 0 or not result.stdout.strip():
        return None
    selected = result.stdout.strip().splitlines()[0]
    match = _SUFFIX_ID.search(selected)
    if not match:
        raise AudioControlError("The device menu returned an unrecognized selection.")
    selected_id = int(match.group(1))
    if not any(object_id == selected_id and label in selected for label, object_id in choices):
        raise AudioControlError("The selected audio device was not in the current device list.")
    return selected_id


def run_menu(runner: Runner = subprocess.run) -> str | None:
    """Open an interactive Fuzzel menu, then switch only the chosen default."""
    outputs = list_devices("output", runner=runner)
    inputs = list_devices("input", runner=runner)
    categories: list[tuple[str, str]] = []
    if outputs:
        current = next((d.name for d in outputs if d.is_default), "automatic")
        categories.append((f"Playback output — current: {_short_name(current)}", "output"))
    if inputs:
        current = next((d.name for d in inputs if d.is_default), "automatic")
        categories.append((f"Microphone / input — current: {_short_name(current)}", "input"))
    selected_kind_id = _choose_fuzzel(
        [(label, index + 1) for index, (label, _kind) in enumerate(categories)],
        "Audio device  ",
        runner,
    )
    if selected_kind_id is None:
        return None
    kind = categories[selected_kind_id - 1][1]
    devices = outputs if kind == "output" else inputs
    selected_id = _choose_fuzzel(
        [(_short_name(device.name, 54), device.object_id) for device in devices],
        "Output  " if kind == "output" else "Input  ",
        runner,
    )
    if selected_id is None:
        return None
    set_default_device(kind, selected_id, runner=runner)
    selected = next(device for device in devices if device.object_id == selected_id)
    return f"Default {kind} changed to {selected.name}"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--status", action="store_true", help="print Waybar JSON status")
    group.add_argument("--menu", action="store_true", help="open the Fuzzel device selector")
    group.add_argument("--list", choices=("output", "input"), help="list devices as JSON")
    args = parser.parse_args(argv)
    try:
        if args.status:
            print(json.dumps(status_data(), ensure_ascii=False))
        elif args.list:
            print(json.dumps([device.__dict__ for device in list_devices(args.list)], ensure_ascii=False))
        else:
            message = run_menu()
            if message:
                print(message)
        return 0
    except (AudioControlError, ValueError) as exc:
        print(f"Audio selector: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
