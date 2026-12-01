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
import tempfile
import unicodedata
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



_ALIAS_SCHEMA = 1
_ALIAS_MAX_BYTES = 32_768
_ALIAS_NAME_LIMIT = 48


def _alias_config_path(*, create: bool = False) -> Path | None:
    """Resolve a private alias file strictly below the current user's home."""
    try:
        home = Path.home().resolve(strict=True)
    except OSError as exc:
        raise AudioControlError(f"Could not resolve the home directory: {exc}") from exc
    raw_config = os.environ.get("XDG_CONFIG_HOME")
    requested = Path(raw_config) if raw_config else home / ".config"
    if not requested.is_absolute():
        raise AudioControlError("XDG_CONFIG_HOME must be an absolute path.")
    config_home = Path(os.path.abspath(os.fspath(requested)))
    protected = Path("/mnt/storage")
    if (
        config_home == home
        or home not in config_home.parents
        or config_home == protected
        or protected in config_home.parents
    ):
        raise AudioControlError("Audio aliases must be stored in a user-owned config directory, not protected storage.")

    current = home
    try:
        for component in config_home.relative_to(home).parts:
            current = current / component
            try:
                info = current.lstat()
            except FileNotFoundError:
                if not create:
                    return None
                current.mkdir(mode=0o700)
                info = current.lstat()
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
                raise AudioControlError("Audio alias config path contains a symlink or non-directory.")
            if info.st_uid != os.getuid():
                raise AudioControlError("Audio alias config directory is not owned by the current user.")

        directory = config_home / "arch-hyprland-desktop"
        try:
            info = directory.lstat()
        except FileNotFoundError:
            if not create:
                return None
            directory.mkdir(mode=0o700)
            info = directory.lstat()
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            raise AudioControlError("Audio alias directory is not a regular directory.")
        if info.st_uid != os.getuid():
            raise AudioControlError("Audio alias directory is not owned by the current user.")
        if info.st_mode & 0o077:
            os.chmod(directory, 0o700)
        path = directory / "audio-device-aliases.json"
        try:
            info = path.lstat()
        except FileNotFoundError:
            return path
        if (
            stat.S_ISLNK(info.st_mode)
            or not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_nlink != 1
            or info.st_size > _ALIAS_MAX_BYTES
        ):
            raise AudioControlError("Audio alias file must be a small, user-owned regular file.")
        return path
    except OSError as exc:
        raise AudioControlError(f"Could not access the audio alias file safely: {exc}") from exc


def _normalize_alias(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("Device names must be text.")
    cleaned = value.strip()
    if not cleaned or len(cleaned) > _ALIAS_NAME_LIMIT:
        raise ValueError(f"Choose a name from 1 to {_ALIAS_NAME_LIMIT} characters.")
    if any(unicodedata.category(character) in {"Cc", "Cf"} for character in cleaned):
        raise ValueError("Device names cannot contain control or formatting characters.")
    return cleaned


def load_device_aliases() -> dict[str, dict[str, str]]:
    """Read aliases keyed by device kind and stable PipeWire node name."""
    path = _alias_config_path()
    if path is None or not path.exists():
        return {"output": {}, "input": {}}
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise AudioControlError(f"Could not read saved audio names: {exc}") from exc
    if (
        not isinstance(data, dict)
        or data.get("schema") != _ALIAS_SCHEMA
        or not isinstance(data.get("aliases"), dict)
        or set(data["aliases"]) - {"output", "input"}
    ):
        raise AudioControlError("Saved audio names have an unsupported format.")
    result: dict[str, dict[str, str]] = {"output": {}, "input": {}}
    for kind in ("output", "input"):
        entries = data["aliases"].get(kind, {})
        if not isinstance(entries, dict):
            raise AudioControlError("Saved audio names contain an invalid device map.")
        for node_name, alias in entries.items():
            if not isinstance(node_name, str) or not node_name or len(node_name) > 256:
                raise AudioControlError("Saved audio names contain an invalid device identity.")
            try:
                result[kind][node_name] = _normalize_alias(alias)
            except ValueError as exc:
                raise AudioControlError(f"Saved audio name is invalid: {exc}") from exc
    return result


def device_alias(device: AudioDevice, aliases: dict[str, dict[str, str]] | None = None) -> str | None:
    if aliases is None:
        aliases = load_device_aliases()
    return aliases.get(device.kind, {}).get(device.name)


def display_device_name(device: AudioDevice, aliases: dict[str, dict[str, str]] | None = None) -> str:
    return device_alias(device, aliases) or device.name


def set_device_alias(device: AudioDevice, alias: str | None) -> None:
    """Persist or clear a friendly name without changing the PipeWire node."""
    if device.kind not in {"output", "input"} or not device.name:
        raise ValueError("Invalid audio device identity.")
    aliases = load_device_aliases()
    if alias is None:
        aliases[device.kind].pop(device.name, None)
    else:
        aliases[device.kind][device.name] = _normalize_alias(alias)
    path = _alias_config_path(create=True)
    if path is None:
        raise AudioControlError("Could not create the audio alias directory.")
    payload = json.dumps(
        {"schema": _ALIAS_SCHEMA, "aliases": aliases},
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
    ) + "\n"
    temporary_path = None
    try:
        descriptor, temporary_name = tempfile.mkstemp(prefix=".audio-device-aliases.", dir=path.parent)
        temporary_path = Path(temporary_name)
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, path)
        temporary_path = None
        directory_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    except OSError as exc:
        raise AudioControlError(f"Could not save the audio device name: {exc}") from exc
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink()
            except OSError:
                pass


def _choose_fuzzel_option(
    choices: list[tuple[str, str]],
    prompt: str,
    runner: Runner = subprocess.run,
) -> str | None:
    if not choices:
        return None
    labels = [label for label, _value in choices]
    anchor, margins = _fuzzel_position()
    try:
        result = runner(
            [
                "fuzzel", "--dmenu", "--prompt", prompt,
                "--anchor", anchor, "--width", "56",
                "--lines", str(min(14, len(labels))), "--minimal-lines",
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
    for label, value in choices:
        if selected == label:
            return value
    raise AudioControlError("The audio dropdown returned an unrecognized action.")


def _prompt_fuzzel_text(
    current_name: str,
    runner: Runner = subprocess.run,
) -> str | None:
    """Open a one-line text-entry prompt anchored to the active Waybar edge."""
    anchor, margins = _fuzzel_position()
    prompt = f"Device name (current: {_short_name(current_name, 24)}): "
    try:
        result = runner(
            [
                "fuzzel", "--dmenu", "--prompt", prompt,
                "--anchor", anchor, "--width", "52",
                "--lines", "1", "--minimal-lines",
                *margins,
            ],
            input="",
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AudioControlError(f"Could not open the device-name prompt: {exc}") from exc
    if result.returncode != 0 or not result.stdout.strip():
        return None
    try:
        return _normalize_alias(result.stdout.strip().splitlines()[0])
    except ValueError as exc:
        raise AudioControlError(str(exc)) from exc

def status_data(runner: Runner = subprocess.run) -> dict[str, str]:
    try:
        outputs = list_devices("output", runner=runner)
        inputs = list_devices("input", runner=runner)
        default_output = next((d for d in outputs if d.is_default), None)
        default_input = next((d for d in inputs if d.is_default), None)
        aliases = load_device_aliases()
        output_label = display_device_name(default_output, aliases) if default_output else "none"
        input_label = display_device_name(default_input, aliases) if default_input else "none"
        output_name = _short_name(output_label) if default_output else "none"
        input_name = _short_name(input_label) if default_input else "none"
        tooltip = (
            f"Playback: {output_label if default_output else 'No default output'}"
            + (f" ({default_output.name})" if default_output and device_alias(default_output, aliases) else "")
            + f"\nInput: {input_label if default_input else 'No default input'}"
            + (f" ({default_input.name})" if default_input and device_alias(default_input, aliases) else "")
            + "\nClick to switch or rename an audio device"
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
        aliases = load_device_aliases()
        shown_name = display_device_name(current, aliases) if current else "none"
        short = _short_name(shown_name, 22) if current else "none"
        prefix = "OUT" if kind == "output" else "MIC"
        label = "Playback output" if kind == "output" else "Microphone input"
        hardware_note = f" ({current.name})" if current and device_alias(current, aliases) else ""
        return {
            "text": f"{prefix} {short}",
            "tooltip": f"{label}: {shown_name if current else 'No default device'}{hardware_note}\nClick to choose or rename a device",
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
    """Choose, rename or restore a device from one Waybar-anchored audio menu."""
    if kind not in {None, "output", "input"}:
        raise ValueError("kind must be output, input or None")
    outputs = list_devices("output", runner=runner) if kind in {None, "output"} else []
    inputs = list_devices("input", runner=runner) if kind in {None, "input"} else []
    devices = [("output", device) for device in outputs] + [("input", device) for device in inputs]
    if not devices:
        if kind == "output":
            raise AudioControlError("No playback outputs are currently available.")
        if kind == "input":
            raise AudioControlError("No microphone inputs are currently available.")
        raise AudioControlError("No audio devices are currently available.")

    aliases = load_device_aliases()
    choices: list[tuple[str, str]] = []
    for device_kind, device in devices:
        prefix = "OUTPUT" if device_kind == "output" else "MIC"
        shown_name = display_device_name(device, aliases)
        current = "✓ " if device.is_default else ""
        choices.append((
            f"{prefix} {current}{_short_name(shown_name, 32)} · Set default (#{device.object_id})",
            f"use:{device_kind}:{device.object_id}",
        ))
        choices.append((
            f"RENAME {prefix} · {_short_name(shown_name, 32)} (#{device.object_id})",
            f"rename:{device_kind}:{device.object_id}",
        ))
        if device_alias(device, aliases):
            choices.append((
                f"RESTORE {prefix} hardware name · {_short_name(shown_name, 28)} (#{device.object_id})",
                f"reset:{device_kind}:{device.object_id}",
            ))

    selected_action = _choose_fuzzel_option(choices, "Audio · choose action  ", runner)
    if selected_action is None:
        return None
    try:
        action, selected_kind, raw_id = selected_action.split(":")
        selected_id = int(raw_id)
    except (ValueError, AttributeError) as exc:
        raise AudioControlError("The audio dropdown returned an invalid device action.") from exc
    if action not in {"use", "rename", "reset"} or selected_kind not in {"output", "input"}:
        raise AudioControlError("The audio dropdown returned an unsupported device action.")

    # Object IDs are ephemeral. Re-enumerate immediately before every action.
    current_devices = list_devices(selected_kind, runner=runner)
    selected = next((item for item in current_devices if item.object_id == selected_id), None)
    if selected is None:
        raise AudioControlError("That audio device is no longer available. Refresh and try again.")
    if action == "use":
        set_default_device(selected_kind, selected_id, runner=runner)
        return f"Default {selected_kind} changed to {display_device_name(selected)}"
    if action == "reset":
        set_device_alias(selected, None)
        return f"Restored the hardware name for {selected.name}"
    existing_alias = device_alias(selected)
    entered_name = _prompt_fuzzel_text(existing_alias or selected.name, runner)
    if entered_name is None:
        return None
    set_device_alias(selected, entered_name)
    return f"Renamed {selected_kind} to {entered_name}"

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
