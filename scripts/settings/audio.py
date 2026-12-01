#!/usr/bin/env python3
"""Waybar audio device status and safe PipeWire/WirePlumber default switching."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path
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


def status_data_for_kind(kind: str, runner: Runner = subprocess.run) -> dict[str, str]:
    if kind not in {"output", "input"}:
        raise ValueError("kind must be output or input")
    try:
        devices = list_devices(kind, runner=runner)
        current = next((device for device in devices if device.is_default), None)
        short = _short_name(current.name, 22) if current else "none"
        prefix = "OUT" if kind == "output" else "MIC"
        label = "Playback output" if kind == "output" else "Microphone input"
        return {
            "text": f"{prefix} {short}",
            "tooltip": f"{label}: {current.name if current else 'No default device'}\nClick to choose a device",
            "class": "audio-ok" if current else "audio-warning",
        }
    except (AudioControlError, ValueError) as exc:
        return {
            "text": "OUT unavailable" if kind == "output" else "MIC unavailable",
            "tooltip": f"PipeWire/WirePlumber status unavailable: {exc}",
            "class": "audio-error",
        }


def _fuzzel_position() -> tuple[str, list[str]]:
    """Place the device picker just below or above the configured Waybar edge."""
    protected = Path("/mnt/storage")
    try:
        home = Path.home().resolve(strict=True)
        config_home_value = os.environ.get("XDG_CONFIG_HOME")
        requested = Path(config_home_value) if config_home_value else home / ".config"
        if not requested.is_absolute():
            raise OSError("XDG_CONFIG_HOME is not absolute")
        config_home = Path(os.path.abspath(os.fspath(requested)))
        if (
            config_home == protected
            or protected in config_home.parents
            or config_home == home
            or home not in config_home.parents
        ):
            raise OSError("Waybar config path is outside the permitted home directory")
        current = home
        for component in config_home.relative_to(home).parts:
            current = current / component
            if current.is_symlink():
                raise OSError("Waybar config path contains a symlink")
        config_path = config_home / "waybar" / "config.jsonc"
        for candidate in (config_home / "waybar", config_path):
            if candidate.is_symlink():
                raise OSError("Waybar config path contains a symlink")
        position, thickness = "top", 36
        info = config_path.lstat()
        if stat.S_ISREG(info.st_mode) and info.st_size <= 128_000:
            config = json.loads(config_path.read_text(encoding="utf-8"))
            if isinstance(config, dict) and config.get("position") in {"top", "bottom", "left", "right"}:
                position = config["position"]
                dimension = "width" if position in {"left", "right"} else "height"
                size = config.get(dimension, 36)
                if isinstance(size, int) and not isinstance(size, bool) and 24 <= size <= 120:
                    thickness = size
    except (OSError, UnicodeError, json.JSONDecodeError):
        position, thickness = "top", 36
    offset = str(thickness + 8)
    if position == "bottom":
        return "bottom-right", ["--y-margin", offset, "--x-margin", "12"]
    if position == "left":
        return "top-left", ["--x-margin", offset, "--y-margin", "12"]
    if position == "right":
        return "top-right", ["--x-margin", offset, "--y-margin", "12"]
    return "top-right", ["--y-margin", offset, "--x-margin", "12"]


def _choose_fuzzel(
    choices: list[tuple[str, int]],
    prompt: str,
    runner: Runner = subprocess.run,
) -> int | None:
    if not choices:
        return None
    labels = [f"{label}  (#{object_id})" for label, object_id in choices]
    anchor, margins = _fuzzel_position()
    try:
        result = runner(
            [
                "fuzzel", "--dmenu", "--prompt", prompt,
                "--anchor", anchor, "--width", "52",
                "--lines", str(min(12, len(labels))), "--minimal-lines",
                *margins,
            ],
            input="\n".join(labels) + "\n",
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AudioControlError(f"Could not open the audio device dropdown: {exc}") from exc
    if result.returncode != 0 or not result.stdout.strip():
        return None
    selected = result.stdout.strip().splitlines()[0]
    match = _SUFFIX_ID.search(selected)
    if not match:
        raise AudioControlError("The device dropdown returned an unrecognized selection.")
    selected_id = int(match.group(1))
    if not any(object_id == selected_id and label in selected for label, object_id in choices):
        raise AudioControlError("The selected audio device was not in the current device list.")
    return selected_id


def run_menu(kind: str | None = None, runner: Runner = subprocess.run) -> str | None:
    """Select an input or output from one compact dropdown attached to Waybar."""
    if kind not in {None, "output", "input"}:
        raise ValueError("kind must be output, input or None")
    outputs = list_devices("output", runner=runner) if kind in {None, "output"} else []
    inputs = list_devices("input", runner=runner) if kind in {None, "input"} else []
    choices: list[tuple[str, int]] = []
    by_id: dict[int, tuple[str, AudioDevice]] = {}
    for device in outputs:
        label = f"OUTPUT  {'✓ ' if device.is_default else ''}{_short_name(device.name, 38)}"
        choices.append((label, device.object_id))
        by_id[device.object_id] = ("output", device)
    for device in inputs:
        label = f"MIC  {'✓ ' if device.is_default else ''}{_short_name(device.name, 38)}"
        choices.append((label, device.object_id))
        by_id[device.object_id] = ("input", device)
    if not choices:
        if kind == "output":
            raise AudioControlError("No playback outputs are currently available.")
        if kind == "input":
            raise AudioControlError("No microphone inputs are currently available.")
        raise AudioControlError("No audio devices are currently available.")
    selected_id = _choose_fuzzel(choices, "Audio · choose device  ", runner)
    if selected_id is None:
        return None
    selected_kind, selected = by_id[selected_id]
    set_default_device(selected_kind, selected_id, runner=runner)
    return f"Default {selected_kind} changed to {selected.name}"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--status", action="store_true", help="print combined Waybar audio status JSON")
    group.add_argument("--status-output", action="store_true", help="print playback-only status JSON")
    group.add_argument("--status-input", action="store_true", help="print microphone-only status JSON")
    group.add_argument("--menu", action="store_true", help="open a combined Waybar-anchored device dropdown")
    group.add_argument("--menu-output", action="store_true", help="choose playback output from a Waybar-anchored dropdown")
    group.add_argument("--menu-input", action="store_true", help="choose microphone input from a Waybar-anchored dropdown")
    group.add_argument("--list", choices=("output", "input"), help="list devices as JSON")
    args = parser.parse_args(argv)
    try:
        if args.status:
            print(json.dumps(status_data(), ensure_ascii=False))
        elif args.status_output:
            print(json.dumps(status_data_for_kind("output"), ensure_ascii=False))
        elif args.status_input:
            print(json.dumps(status_data_for_kind("input"), ensure_ascii=False))
        elif args.list:
            print(json.dumps([device.__dict__ for device in list_devices(args.list)], ensure_ascii=False))
        else:
            selected_kind = "output" if args.menu_output else "input" if args.menu_input else None
            message = run_menu(selected_kind)
            if message:
                print(message)
        return 0
    except (AudioControlError, ValueError) as exc:
        print(f"Audio selector: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
