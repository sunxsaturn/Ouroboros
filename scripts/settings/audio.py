#!/usr/bin/env python3
"""Waybar audio device status and safe PipeWire/WirePlumber default switching."""
from __future__ import annotations

import argparse
from dataclasses import dataclass, replace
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
    display_name: str | None = None
    parent_device_id: int | None = None


@dataclass(frozen=True)
class AudioProfile:
    index: int
    name: str
    availability: str
    priority: int
    is_active: bool = False


@dataclass(frozen=True)
class AudioHardwareDevice:
    object_id: int
    name: str
    display_name: str
    hardware_description: str
    node_labels: tuple[str, ...]
    profiles: tuple[AudioProfile, ...]

    @property
    def active_profile(self) -> AudioProfile | None:
        return next((profile for profile in self.profiles if profile.is_active), None)

    @property
    def is_enabled(self) -> bool:
        active = self.active_profile
        return active is not None and active.index != 0


Runner = CallableRunner = Callable[..., subprocess.CompletedProcess[str]]
_ID_PATTERN = re.compile(r"^\s*(\d+)\s*$")
_SUFFIX_ID = re.compile(r"\(#(\d+)\)$")
_PROFILE_PATTERN = re.compile(r"^\s*(\*)?\s*(\d+)\s+(.+?)\s+\[(available|unavailable|unknown)\]\s+prio=(-?\d+)\s*$")
_VOLUME_PATTERN = re.compile(r"^Volume:\s*([0-9]+(?:\.[0-9]+)?)(?:\s+\[([^]]+)\])?\s*$")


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


def parse_wpctl_devices(output: str) -> list[tuple[int, str]]:
    """Parse hardware-device rows from wpctl's tab-separated listing."""
    devices: list[tuple[int, str]] = []
    seen: set[int] = set()
    for line in output.splitlines():
        fields = [field.strip() for field in line.split("\t")]
        if len(fields) < 3 or not fields[2].lower().endswith("/device"):
            continue
        match = _ID_PATTERN.fullmatch(fields[0].lstrip("*").strip())
        if not match:
            continue
        object_id = int(match.group(1))
        if object_id not in seen:
            devices.append((object_id, fields[1] or f"Audio device {object_id}"))
            seen.add(object_id)
    return devices


def parse_wpctl_profiles(output: str) -> tuple[AudioProfile, ...]:
    """Parse active and selectable profiles from wpctl get-profile output."""
    profiles: list[AudioProfile] = []
    seen: set[int] = set()
    for line in output.splitlines():
        match = _PROFILE_PATTERN.fullmatch(line)
        if not match:
            continue
        index = int(match.group(2))
        if index in seen:
            continue
        profiles.append(AudioProfile(
            index=index,
            name=match.group(3).strip(),
            availability=match.group(4),
            priority=int(match.group(5)),
            is_active=bool(match.group(1)),
        ))
        seen.add(index)
    if not profiles or sum(profile.is_active for profile in profiles) != 1:
        raise AudioControlError("WirePlumber returned an invalid audio profile list.")
    return tuple(profiles)


def parse_pipewire_audio_graph(output: str) -> tuple[
    dict[int, tuple[str, str]], dict[str, tuple[str, int | None]], dict[int, tuple[str, ...]]
]:
    """Parse PipeWire properties using the same endpoint-label rules as QPWGraph."""
    try:
        objects = json.loads(output)
    except json.JSONDecodeError as exc:
        raise AudioControlError("PipeWire returned invalid graph data.") from exc
    if not isinstance(objects, list):
        raise AudioControlError("PipeWire returned an unexpected graph structure.")

    hardware: dict[int, tuple[str, str]] = {}
    nodes: dict[str, tuple[str, int | None]] = {}
    by_device: dict[int, list[str]] = {}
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
                device_name = str(props.get("device.name") or "")
                description = str(
                    props.get("device.description") or props.get("device.nick") or device_name
                )
                hardware[object_id] = (device_name, description)
        elif item.get("type") == "PipeWire:Interface:Node":
            if props.get("media.class") not in {"Audio/Sink", "Audio/Source"}:
                continue
            node_name = str(props.get("node.name") or "")
            if not node_name:
                continue
            label = str(
                props.get("node.description") or props.get("node.nick")
                or props.get("node.name") or "node"
            )
            app_name = str(props.get("application.name") or "")
            if app_name and app_name != label:
                label = f"{app_name}/{label}"
            try:
                device_id = int(props["device.id"]) if props.get("device.id") is not None else None
            except (TypeError, ValueError):
                device_id = None
            nodes[node_name] = (label, device_id)
            if device_id is not None:
                by_device.setdefault(device_id, [])
                if label not in by_device[device_id]:
                    by_device[device_id].append(label)
    return hardware, nodes, {key: tuple(value) for key, value in by_device.items()}


def _pipewire_audio_graph(
    runner: Runner = subprocess.run,
) -> tuple[dict[int, tuple[str, str]], dict[str, tuple[str, int | None]], dict[int, tuple[str, ...]]]:
    output = run_command(["pw-dump"], timeout=10.0, runner=runner)
    return parse_pipewire_audio_graph(output)


def list_devices(kind: str, runner: Runner = subprocess.run) -> list[AudioDevice]:
    """Return output/input endpoints with the exact human labels shown by QPWGraph."""
    wpctl_kind = {"output": "sinks", "input": "sources"}.get(kind)
    if wpctl_kind is None:
        raise ValueError("kind must be 'output' or 'input'")
    output = run_command(["wpctl", "list", "audio", wpctl_kind], runner=runner)
    devices = parse_wpctl_list(output, kind)
    try:
        _hardware, nodes, _by_device = _pipewire_audio_graph(runner=runner)
    except AudioControlError:
        nodes = {}
    return [
        replace(
            device,
            display_name=nodes.get(device.name, (device.name, None))[0],
            parent_device_id=nodes.get(device.name, (device.name, None))[1],
        )
        for device in devices
    ]


def list_hardware_devices(runner: Runner = subprocess.run) -> list[AudioHardwareDevice]:
    """Enumerate hardware cards, QPWGraph endpoint labels and available profiles."""
    raw_devices = run_command(["wpctl", "list", "audio", "devices"], runner=runner)
    rows = parse_wpctl_devices(raw_devices)
    hardware, _nodes, node_labels = _pipewire_audio_graph(runner=runner)
    result: list[AudioHardwareDevice] = []
    for object_id, name in rows:
        profiles = parse_wpctl_profiles(
            run_command(["wpctl", "get-profile", str(object_id)], runner=runner)
        )
        _device_name, description = hardware.get(object_id, ("", name))
        description = description or name
        labels = node_labels.get(object_id, ())
        result.append(AudioHardwareDevice(
            object_id=object_id,
            name=name,
            display_name=" · ".join(labels) if labels else description,
            hardware_description=description,
            node_labels=labels,
            profiles=profiles,
        ))
    return result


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
    if config_home == home or home not in config_home.parents:
        raise AudioControlError("Audio aliases must be stored inside the user's home directory.")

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
    """Return the PipeWire endpoint label shown by QPWGraph.

    The aliases argument remains for source compatibility, but custom aliases
    no longer override the real PipeWire/QPWGraph name.
    """
    return device.display_name or device.name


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


_PROFILE_SCHEMA = 1
_PROFILE_MAX_BYTES = 32_768


def _profile_preferences_path(*, create: bool = False) -> Path | None:
    alias_path = _alias_config_path(create=create)
    if alias_path is None:
        return None
    path = alias_path.with_name("audio-device-profiles.json")
    try:
        info = path.lstat()
    except FileNotFoundError:
        return path
    if (
        stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.getuid() or info.st_nlink != 1
        or info.st_size > _PROFILE_MAX_BYTES
    ):
        raise AudioControlError("Audio profile preferences must be a small, user-owned regular file.")
    return path


def load_preferred_audio_profiles() -> dict[str, int]:
    path = _profile_preferences_path()
    if path is None or not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise AudioControlError(f"Could not read saved audio profiles: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema") != _PROFILE_SCHEMA or not isinstance(data.get("profiles"), dict):
        raise AudioControlError("Saved audio profile preferences have an unsupported format.")
    result: dict[str, int] = {}
    for name, index in data["profiles"].items():
        if not isinstance(name, str) or not name or len(name) > 256:
            raise AudioControlError("Saved audio profile preferences contain an invalid device identity.")
        if isinstance(index, bool) or not isinstance(index, int) or index <= 0:
            raise AudioControlError("Saved audio profile preferences contain an invalid profile index.")
        result[name] = index
    return result


def remember_audio_profile(device_name: str, profile_index: int) -> None:
    if not isinstance(device_name, str) or not device_name or len(device_name) > 256:
        raise ValueError("Invalid PipeWire device identity.")
    if isinstance(profile_index, bool) or not isinstance(profile_index, int) or profile_index <= 0:
        raise ValueError("A remembered profile must be a non-Off profile index.")
    profiles = load_preferred_audio_profiles()
    profiles[device_name] = profile_index
    path = _profile_preferences_path(create=True)
    if path is None:
        raise AudioControlError("Could not create the audio profile preference directory.")
    payload = json.dumps({"schema": _PROFILE_SCHEMA, "profiles": profiles},
                         ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    temporary_path = None
    try:
        descriptor, temporary_name = tempfile.mkstemp(prefix=".audio-device-profiles.", dir=path.parent)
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
        raise AudioControlError(f"Could not save the preferred audio profile: {exc}") from exc
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink()
            except OSError:
                pass


def set_device_profile(
    object_id: int,
    profile_index: int,
    *,
    expected_name: str | None = None,
    runner: Runner = subprocess.run,
) -> None:
    """Enable/disable a hardware device using a verified WirePlumber profile."""
    if (
        isinstance(object_id, bool) or not isinstance(object_id, int) or object_id <= 0
        or isinstance(profile_index, bool) or not isinstance(profile_index, int) or profile_index < 0
    ):
        raise ValueError("Invalid audio device profile selection.")
    devices = parse_wpctl_devices(
        run_command(["wpctl", "list", "audio", "devices"], runner=runner)
    )
    current_name = next((name for device_id, name in devices if device_id == object_id), None)
    if current_name is None or (expected_name is not None and current_name != expected_name):
        raise AudioControlError("That audio device is no longer available. Refresh and try again.")
    profiles = parse_wpctl_profiles(
        run_command(["wpctl", "get-profile", str(object_id)], runner=runner)
    )
    target = next((profile for profile in profiles if profile.index == profile_index), None)
    if target is None:
        raise AudioControlError("That profile is no longer available. Refresh and try again.")
    if target.availability == "unavailable" and not target.is_active:
        raise AudioControlError("That audio profile is currently unavailable.")
    active = next(profile for profile in profiles if profile.is_active)
    if profile_index == 0 and active.index != 0:
        remember_audio_profile(current_name, active.index)
    run_command(["wpctl", "set-profile", str(object_id), str(profile_index)], runner=runner)
    confirmed = parse_wpctl_profiles(
        run_command(["wpctl", "get-profile", str(object_id)], runner=runner)
    )
    active_after = next(profile for profile in confirmed if profile.is_active)
    if active_after.index != profile_index:
        raise AudioControlError("WirePlumber did not confirm the requested audio profile.")
    if profile_index > 0:
        remember_audio_profile(current_name, profile_index)


def _query_volume(object_id: int, runner: Runner = subprocess.run) -> tuple[float, bool]:
    if isinstance(object_id, bool) or not isinstance(object_id, int) or object_id <= 0:
        raise ValueError("Invalid PipeWire audio object ID.")
    output = run_command(["wpctl", "get-volume", str(object_id)], runner=runner).strip()
    match = _VOLUME_PATTERN.fullmatch(output)
    if not match:
        raise AudioControlError("WirePlumber returned an unrecognized volume value.")
    value = float(match.group(1))
    if not 0.0 <= value <= 1.5:
        raise AudioControlError("WirePlumber returned a volume outside the supported range.")
    muted = "MUTED" in (match.group(2) or "").upper()
    return value, muted


def get_device_volume(kind: str, object_id: int, *, runner: Runner = subprocess.run) -> tuple[float, bool]:
    """Read the volume of a currently enumerated output or input endpoint."""
    if kind not in {"output", "input"}:
        raise ValueError("kind must be 'output' or 'input'")
    if not any(device.object_id == object_id for device in list_devices(kind, runner=runner)):
        raise AudioControlError("That audio endpoint is no longer available. Refresh and try again.")
    return _query_volume(object_id, runner=runner)


def set_device_volume(kind: str, object_id: int, volume: float, *, runner: Runner = subprocess.run) -> float:
    """Set a device volume from 0% to 100%, then verify the new value."""
    if kind not in {"output", "input"}:
        raise ValueError("kind must be 'output' or 'input'")
    if isinstance(volume, bool) or not isinstance(volume, (int, float)) or not 0.0 <= float(volume) <= 1.0:
        raise ValueError("Volume must be between 0.0 and 1.0.")
    if not any(device.object_id == object_id for device in list_devices(kind, runner=runner)):
        raise AudioControlError("That audio endpoint is no longer available. Refresh and try again.")
    target = round(float(volume), 2)
    run_command(["wpctl", "set-volume", str(object_id), f"{target:.2f}"], runner=runner)
    actual, _muted = _query_volume(object_id, runner=runner)
    if abs(actual - target) > 0.025:
        raise AudioControlError("WirePlumber did not confirm the requested volume.")
    return actual


def set_device_muted(kind: str, object_id: int, muted: bool, *, runner: Runner = subprocess.run) -> bool:
    """Mute or unmute a currently enumerated endpoint and verify the state."""
    if kind not in {"output", "input"} or not isinstance(muted, bool):
        raise ValueError("Invalid audio mute request.")
    if not any(device.object_id == object_id for device in list_devices(kind, runner=runner)):
        raise AudioControlError("That audio endpoint is no longer available. Refresh and try again.")
    run_command(["wpctl", "set-mute", str(object_id), "1" if muted else "0"], runner=runner)
    _volume, actual = _query_volume(object_id, runner=runner)
    if actual != muted:
        raise AudioControlError("WirePlumber did not confirm the requested mute state.")
    return actual


def adjust_default_volume(delta: float, runner: Runner = subprocess.run) -> float:
    """Raise or lower the default playback endpoint in bounded five-percent steps."""
    if isinstance(delta, bool) or not isinstance(delta, (int, float)) or abs(float(delta)) > 0.10:
        raise ValueError("Volume adjustment must be between -10% and +10%.")
    devices = list_devices("output", runner=runner)
    current = next((device for device in devices if device.is_default), None)
    if current is None:
        raise AudioControlError("No default playback endpoint is available.")
    value, _muted = _query_volume(current.object_id, runner=runner)
    return set_device_volume(
        "output", current.object_id, min(1.0, max(0.0, value + float(delta))),
        runner=runner,
    )


def _choose_fuzzel_option(
    choices: list[str],
    prompt: str,
    runner: Runner = subprocess.run,
) -> str | None:
    """Return one exact option from a Waybar-anchored Fuzzel menu."""
    if not choices:
        return None
    anchor, margins = _fuzzel_position()
    try:
        result = runner(
            [
                "fuzzel", "--dmenu", "--prompt", prompt,
                "--anchor", anchor, "--width", "56",
                "--lines", str(min(10, len(choices))), "--minimal-lines",
                *margins,
            ],
            input="\n".join(choices) + "\n",
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AudioControlError(f"Could not open the Waybar volume menu: {exc}") from exc
    if result.returncode != 0 or not result.stdout.strip():
        return None
    selected = result.stdout.strip().splitlines()[0]
    if selected not in choices:
        raise AudioControlError("The volume menu returned an unrecognized selection.")
    return selected


def run_volume_menu(runner: Runner = subprocess.run) -> str | None:
    """Open an anchored two-stage menu to set individual playback/microphone levels."""
    outputs = list_devices("output", runner=runner)
    inputs = list_devices("input", runner=runner)
    devices = [("output", device) for device in outputs] + [("input", device) for device in inputs]
    if not devices:
        raise AudioControlError("No playback or microphone devices are currently available.")

    choices: list[tuple[str, int]] = []
    by_id: dict[int, tuple[str, AudioDevice]] = {}
    for kind, device in devices:
        if device.object_id in by_id:
            raise AudioControlError("PipeWire returned an ambiguous audio device ID.")
        try:
            volume, muted = get_device_volume(kind, device.object_id, runner=runner)
            volume_label = f"{round(min(volume, 1.0) * 100)}%"
            mute_label = " · muted" if muted else ""
        except (AudioControlError, ValueError):
            volume_label = "volume unavailable"
            mute_label = ""
        prefix = "OUT" if kind == "output" else "MIC"
        default_label = " · default" if device.is_default else ""
        choices.append((
            f"{prefix} · {display_device_name(device)} · {volume_label}{mute_label}{default_label}",
            device.object_id,
        ))
        by_id[device.object_id] = (kind, device)

    selected_id = _choose_fuzzel(choices, "Volume · device  ", runner)
    if selected_id is None:
        return None
    kind, device = by_id[selected_id]
    current_volume, current_muted = get_device_volume(kind, device.object_id, runner=runner)
    current_percent = round(min(current_volume, 1.0) * 100)
    options = [f"Set {value}%" for value in range(0, 101, 5)]
    options.extend(("Mute", "Unmute", "Cancel"))
    prompt = f"{'Playback' if kind == 'output' else 'Microphone'} · {display_device_name(device)} · {current_percent}%{' muted' if current_muted else ''}  "
    selection = _choose_fuzzel_option(options, prompt, runner)
    if selection is None or selection == "Cancel":
        return None
    if selection == "Mute":
        set_device_muted(kind, device.object_id, True, runner=runner)
        return f"Muted {display_device_name(device)}."
    if selection == "Unmute":
        set_device_muted(kind, device.object_id, False, runner=runner)
        return f"Unmuted {display_device_name(device)}."
    match = re.fullmatch(r"Set (100|[0-9]{1,2})%", selection)
    if match is None:
        raise AudioControlError("The selected volume level was invalid.")
    target = int(match.group(1)) / 100
    set_device_volume(kind, device.object_id, target, runner=runner)
    return f"{display_device_name(device)} set to {round(target * 100)}%."



def status_data(runner: Runner = subprocess.run) -> dict[str, str]:
    try:
        outputs = list_devices("output", runner=runner)
        inputs = list_devices("input", runner=runner)
        default_output = next((d for d in outputs if d.is_default), None)
        default_input = next((d for d in inputs if d.is_default), None)
        output_label = display_device_name(default_output) if default_output else "none"
        input_label = display_device_name(default_input) if default_input else "none"
        output_name = _short_name(output_label) if default_output else "none"
        input_name = _short_name(input_label) if default_input else "none"
        volume_text = ""
        mute_text = ""
        if default_output is not None:
            try:
                volume, muted = _query_volume(default_output.object_id, runner=runner)
                volume_text = f" {round(min(volume, 1.0) * 100)}%"
                mute_text = " · muted" if muted else ""
            except AudioControlError:
                pass
        tooltip = (
            f"Playback: {output_label if default_output else 'No default output'}"
            + f"\nInput: {input_label if default_input else 'No default input'}"
            + f"\nVolume: {volume_text.strip() or 'unavailable'}{mute_text}"
            + "\nClick to choose output/input, adjust volume and mute · scroll for playback steps"
        )
        return {
            "text": "♫",
            "tooltip": tooltip,
            "class": "audio-muted" if mute_text else ("audio-ok" if default_output and default_input else "audio-warning"),
        }
    except (AudioControlError, ValueError) as exc:
        return {
            "text": "♫",
            "tooltip": f"PipeWire/WirePlumber status unavailable: {exc}",
            "class": "audio-error",
        }


def status_data_for_kind(kind: str, runner: Runner = subprocess.run) -> dict[str, str]:
    if kind not in {"output", "input"}:
        raise ValueError("kind must be output or input")
    try:
        devices = list_devices(kind, runner=runner)
        current = next((device for device in devices if device.is_default), None)
        shown_name = display_device_name(current) if current else "none"
        short = _short_name(shown_name, 22) if current else "none"
        prefix = "OUT" if kind == "output" else "MIC"
        label = "Playback output" if kind == "output" else "Microphone input"
        return {
            "text": f"{prefix} {short}",
            "tooltip": f"{label}: {shown_name if current else 'No default device'}\nManage devices in Settings · Audio",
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
    try:
        home = Path.home().resolve(strict=True)
        config_home_value = os.environ.get("XDG_CONFIG_HOME")
        requested = Path(config_home_value) if config_home_value else home / ".config"
        if not requested.is_absolute():
            raise OSError("XDG_CONFIG_HOME is not absolute")
        config_home = Path(os.path.abspath(os.fspath(requested)))
        if config_home == home or home not in config_home.parents:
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
                "--anchor", anchor, "--width", "84",
                "--lines", str(min(8, len(labels))), "--minimal-lines",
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
    """Open a compact device-only selector anchored to the Waybar edge."""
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

    choices: list[tuple[str, int]] = []
    by_id: dict[int, tuple[str, AudioDevice]] = {}
    for device_kind, device in devices:
        if device.object_id in by_id:
            raise AudioControlError("PipeWire returned an ambiguous audio device ID.")
        prefix = "OUT" if device_kind == "output" else "MIC"
        shown_name = display_device_name(device)
        marker = " ✓" if device.is_default else ""
        choices.append((f"{prefix} · {shown_name}{marker}", device.object_id))
        by_id[device.object_id] = (device_kind, device)

    selected_id = _choose_fuzzel(choices, "Audio  ", runner)
    if selected_id is None:
        return None
    selected_kind, selected = by_id[selected_id]
    set_default_device(selected_kind, selected_id, runner=runner)
    return f"Default {selected_kind} changed to {display_device_name(selected)}"


def run_volume_slider() -> None:
    """Show one live Waybar popup with output/input selectors, sliders and mute switches."""
    try:
        import gi
        gi.require_version("Gtk", "4.0")
        from gi.repository import Gio, Gtk
    except (ImportError, ValueError) as exc:
        raise AudioControlError("GTK4 is required for the Waybar audio controls.") from exc

    application = Gtk.Application(
        application_id="org.ouroboros.AudioControls",
        flags=Gio.ApplicationFlags.DEFAULT_FLAGS,
    )

    def activate(app):
        # Repeated Waybar activations present the existing window.
        existing_windows = list(app.get_windows())
        if existing_windows:
            existing_windows[0].present()
            return

        window = Gtk.ApplicationWindow(application=app)
        window.set_title("Audio controls")
        window.set_default_size(440, 470)
        window.set_resizable(False)
        window.set_decorated(False)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        outer.set_margin_top(16)
        outer.set_margin_bottom(14)
        outer.set_margin_start(16)
        outer.set_margin_end(16)
        outer.add_css_class("settings-card")

        heading = Gtk.Label(label="Audio controls", xalign=0)
        heading.add_css_class("title-2")
        outer.append(heading)
        status = Gtk.Label(
            label="Choose the default device, adjust its level or mute it.",
            xalign=0,
            wrap=True,
        )
        status.add_css_class("dim-label")
        outer.append(status)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_min_content_height(300)
        scroll.set_vexpand(True)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        scroll.set_child(content)
        outer.append(scroll)

        refreshers = []

        def add_endpoint_section(kind: str, title: str) -> None:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            card.add_css_class("settings-card")
            label = Gtk.Label(label=title, xalign=0)
            label.add_css_class("settings-field-label")
            card.append(label)

            selector = Gtk.DropDown.new(Gtk.StringList.new(["Discovering devices…"]), None)
            selector.set_hexpand(True)
            card.append(selector)

            level_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
            scale.set_draw_value(False)
            scale.set_digits(0)
            scale.set_hexpand(True)
            percent = Gtk.Label(label="—", xalign=1)
            percent.set_width_chars(5)
            level_row.append(scale)
            level_row.append(percent)
            card.append(level_row)

            mute_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            mute_label = Gtk.Label(label="Mute", xalign=0)
            mute_label.set_hexpand(True)
            mute = Gtk.Switch()
            mute_row.append(mute_label)
            mute_row.append(mute)
            card.append(mute_row)
            content.append(card)

            state = {
                "devices": [],
                "device": None,
                "syncing": False,
                "last_percent": 0,
                "last_muted": False,
            }

            def load_controls() -> None:
                device = state["device"]
                state["syncing"] = True
                if device is None:
                    scale.set_sensitive(False)
                    mute.set_sensitive(False)
                    scale.set_value(0)
                    percent.set_text("—")
                    mute.set_active(False)
                    state["syncing"] = False
                    return
                try:
                    volume, muted = get_device_volume(kind, device.object_id)
                    value = round(min(1.0, max(0.0, volume)) * 100)
                    state["last_percent"] = value
                    state["last_muted"] = muted
                    scale.set_value(value)
                    percent.set_text(f"{value}%")
                    mute.set_active(muted)
                    scale.set_sensitive(True)
                    mute.set_sensitive(True)
                except (AudioControlError, ValueError) as exc:
                    scale.set_sensitive(False)
                    mute.set_sensitive(False)
                    percent.set_text("—")
                    status.set_text(f"{display_device_name(device)}: {exc}")
                state["syncing"] = False

            def set_selector(devices: list[AudioDevice], preferred_id: int | None = None) -> None:
                state["syncing"] = True
                state["devices"] = devices
                if devices:
                    labels = [
                        display_device_name(device)
                        + ("  · default" if device.is_default else "")
                        for device in devices
                    ]
                    selector.set_model(Gtk.StringList.new(labels))
                    selected_index = next(
                        (
                            index for index, device in enumerate(devices)
                            if device.object_id == preferred_id
                        ),
                        next(
                            (index for index, device in enumerate(devices) if device.is_default),
                            0,
                        ),
                    )
                    selector.set_selected(selected_index)
                    selector.set_sensitive(True)
                    state["device"] = devices[selected_index]
                else:
                    selector.set_model(Gtk.StringList.new([f"No {title.lower()} available"]))
                    selector.set_selected(0)
                    selector.set_sensitive(False)
                    state["device"] = None
                state["syncing"] = False
                load_controls()

            def refresh_devices() -> None:
                preferred_id = None
                try:
                    devices = list_devices(kind)
                except (AudioControlError, ValueError) as exc:
                    set_selector([], None)
                    status.set_text(f"{title}: {exc}")
                    return
                set_selector(devices, preferred_id)
                if not devices:
                    status.set_text(f"No {title.lower()} are currently available.")
                elif status.get_text().startswith("No ") or "unavailable" in status.get_text().lower():
                    status.set_text("Audio controls are ready. Active streams are not moved.")

            def on_device_selected(widget, _property) -> None:
                if state["syncing"]:
                    return
                index = widget.get_selected()
                devices = state["devices"]
                if index < 0 or index >= len(devices):
                    return
                target = devices[index]
                previous = state["device"]
                if previous is not None and previous.object_id == target.object_id:
                    return
                try:
                    set_default_device(kind, target.object_id)
                    updated = [
                        replace(device, is_default=(device.object_id == target.object_id))
                        for device in devices
                    ]
                    set_selector(updated, target.object_id)
                    status.set_text(
                        f"Default {'playback output' if kind == 'output' else 'microphone'}: "
                        f"{display_device_name(target)}."
                    )
                except (AudioControlError, ValueError) as exc:
                    status.set_text(f"Device unchanged: {exc}")
                    set_selector(devices, previous.object_id if previous is not None else None)

            def on_volume_changed(widget) -> None:
                if state["syncing"]:
                    return
                device = state["device"]
                if device is None:
                    return
                value = int(round(widget.get_value()))
                try:
                    actual = set_device_volume(kind, device.object_id, value / 100.0)
                    state["last_percent"] = round(actual * 100)
                    percent.set_text(f"{state['last_percent']}%")
                    status.set_text("")
                except (AudioControlError, ValueError) as exc:
                    status.set_text(f"Volume unchanged: {exc}")
                    state["syncing"] = True
                    widget.set_value(state["last_percent"])
                    state["syncing"] = False

            def on_mute_changed(widget, *_args) -> None:
                if state["syncing"]:
                    return
                device = state["device"]
                if device is None:
                    return
                requested = widget.get_active()
                try:
                    state["last_muted"] = set_device_muted(kind, device.object_id, requested)
                    status.set_text("")
                except (AudioControlError, ValueError) as exc:
                    status.set_text(f"Mute state unchanged: {exc}")
                    state["syncing"] = True
                    widget.set_active(state["last_muted"])
                    state["syncing"] = False

            selector.connect("notify::selected", on_device_selected)
            scale.connect("value-changed", on_volume_changed)
            mute.connect("notify::active", on_mute_changed)
            refreshers.append(refresh_devices)
            refresh_devices()

        add_endpoint_section("output", "Playback output")
        add_endpoint_section("input", "Microphone input")

        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        refresh = Gtk.Button(label="Refresh devices")
        refresh.connect("clicked", lambda *_args: [callback() for callback in refreshers])
        buttons.append(refresh)
        buttons.set_halign(Gtk.Align.END)
        close = Gtk.Button(label="Close")
        close.connect("clicked", lambda *_args: window.close())
        buttons.append(close)
        outer.append(buttons)

        window.set_child(outer)
        window.present()

    application.connect("activate", activate)
    application.run(["ouroboros-audio-controls"])

def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--status", action="store_true", help="print combined Waybar audio status JSON")
    group.add_argument("--status-output", action="store_true", help="print playback-only status JSON")
    group.add_argument("--status-input", action="store_true", help="print microphone-only status JSON")
    group.add_argument("--menu", action="store_true", help="open a combined Waybar-anchored device dropdown")
    group.add_argument("--volume", action="store_true", help="open the anchored Waybar per-device volume menu")
    group.add_argument("--volume-up", action="store_true", help="raise playback volume by five percent")
    group.add_argument("--volume-down", action="store_true", help="lower playback volume by five percent")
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
        elif args.volume:
            run_volume_slider()
            return 0
        elif args.volume_up:
            adjust_default_volume(0.05)
        elif args.volume_down:
            adjust_default_volume(-0.05)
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
