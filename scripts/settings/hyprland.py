"""Bounded Hyprland Studio preferences and transactional Lua-module apply."""
from __future__ import annotations

import json
import math
import re
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import time
from datetime import datetime, timezone

PROTECTED = Path("/mnt/storage")
LAYOUTS = ("dwindle", "master")
ANIMATION_PRESETS = ("balanced", "expressive", "reduced_motion")
ANIMATION_SPEED_MIN = 3
ANIMATION_SPEED_MAX = 15
LEGACY_FIELDS = {
    "layout", "gaps_in", "gaps_out", "border_size",
    "rounding", "active_opacity", "inactive_opacity",
}


class HyprlandSettingsError(RuntimeError):
    """A Hyprland Studio preference could not be safely applied."""


def default_input_preferences() -> dict[str, object]:
    return {
        "sensitivity": 0.0,
        "accel_profile": "adaptive",
        "left_handed": False,
        "touchpad_natural_scroll": False,
        "tap_to_click": True,
        "disable_while_typing": True,
    }


def normalize_monitor_mode(value: object) -> str:
    if not isinstance(value, str):
        raise HyprlandSettingsError("Choose a mode reported by the connected display.")
    match = re.fullmatch(r"([0-9]{3,5})x([0-9]{3,5})@([0-9]{1,3}(?:\.[0-9]{1,3})?)(?:Hz)?", value.strip())
    if not match:
        raise HyprlandSettingsError("The display mode is not in a supported resolution@refresh format.")
    width, height, refresh = int(match.group(1)), int(match.group(2)), float(match.group(3))
    if not 320 <= width <= 16384 or not 200 <= height <= 16384 or not 1 <= refresh <= 1000:
        raise HyprlandSettingsError("The display mode is outside the supported hardware limits.")
    refresh_text = f"{refresh:.3f}".rstrip("0").rstrip(".")
    return f"{width}x{height}@{refresh_text}"


def available_monitor_scales(mode: object) -> list[float]:
    normalized = normalize_monitor_mode(mode)
    match = re.fullmatch(r"([0-9]+)x([0-9]+)@[0-9]+(?:\.[0-9]+)?", normalized)
    if match is None:
        raise HyprlandSettingsError("The selected display mode has an invalid resolution.")
    width, height = int(match.group(1)), int(match.group(2))
    scales = []
    for step in range(51):
        scale = round(0.5 + step * 0.05, 2)
        logical_width, logical_height = width / scale, height / scale
        if math.isclose(logical_width, round(logical_width), rel_tol=0.0, abs_tol=1e-7) and math.isclose(
            logical_height, round(logical_height), rel_tol=0.0, abs_tol=1e-7
        ):
            scales.append(scale)
    return scales


def normalize_monitor_profiles(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list) or len(value) > 16:
        raise HyprlandSettingsError("Display profiles must be a list containing at most 16 outputs.")
    result = []
    seen = set()
    for entry in value:
        if not isinstance(entry, dict) or set(entry) != {"output", "mode", "position", "scale"}:
            raise HyprlandSettingsError("A display profile contains missing or unknown fields.")
        output = entry["output"]
        if not isinstance(output, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,64}", output):
            raise HyprlandSettingsError("A display output name is invalid.")
        if output in seen:
            raise HyprlandSettingsError("A display output may have only one saved profile.")
        seen.add(output)
        mode = normalize_monitor_mode(entry["mode"])
        position = entry["position"]
        if not isinstance(position, str) or position not in {"auto", "auto-right", "auto-left"}:
            raise HyprlandSettingsError("Choose Automatic, Auto right or Auto left display placement.")
        scale = entry["scale"]
        if isinstance(scale, bool) or not isinstance(scale, (int, float)) or not math.isfinite(float(scale)):
            raise HyprlandSettingsError("Display scale must be a finite number.")
        scale = float(scale)
        if not 0.5 <= scale <= 3.0:
            raise HyprlandSettingsError("Display scale must be between 0.50 and 3.00.")
        step = round((scale - 0.5) / 0.05)
        if not math.isclose(scale, 0.5 + step * 0.05, rel_tol=0.0, abs_tol=1e-7):
            raise HyprlandSettingsError("Display scale must use 0.05 increments.")
        if scale not in available_monitor_scales(mode):
            raise HyprlandSettingsError(
                f"Scale {scale:.2f} does not divide the selected display resolution into whole logical pixels."
            )
        result.append({"output": output, "mode": mode, "position": position, "scale": round(scale, 2)})
    return result


def normalize_input_preferences(value: object) -> dict[str, object]:
    defaults = default_input_preferences()
    if not isinstance(value, dict) or set(value) != set(defaults):
        raise HyprlandSettingsError("Input preferences contain missing or unknown fields.")
    result = dict(defaults)
    result.update(value)
    sensitivity = result["sensitivity"]
    if isinstance(sensitivity, bool) or not isinstance(sensitivity, (int, float)) or not math.isfinite(float(sensitivity)):
        raise HyprlandSettingsError("Pointer sensitivity must be a finite number.")
    sensitivity = float(sensitivity)
    if not -1.0 <= sensitivity <= 1.0:
        raise HyprlandSettingsError("Pointer sensitivity must be between -1.00 and 1.00.")
    quantized = round(sensitivity / 0.05) * 0.05
    if not math.isclose(sensitivity, quantized, rel_tol=0.0, abs_tol=1e-7):
        raise HyprlandSettingsError("Pointer sensitivity must use 0.05 increments.")
    result["sensitivity"] = round(quantized, 2)
    if not isinstance(result["accel_profile"], str) or result["accel_profile"] not in {"adaptive", "flat"}:
        raise HyprlandSettingsError("Choose Adaptive or Flat pointer acceleration.")
    for key in ("left_handed", "touchpad_natural_scroll", "tap_to_click", "disable_while_typing"):
        if not isinstance(result[key], bool):
            raise HyprlandSettingsError(f"{key.replace('_', ' ').title()} must be enabled or disabled.")
    return result


def parse_monitor_inventory(raw: object) -> list[dict[str, object]]:
    try:
        payload = json.loads(raw) if isinstance(raw, (str, bytes, bytearray)) else raw
    except (json.JSONDecodeError, UnicodeError, TypeError) as exc:
        raise HyprlandSettingsError("Hyprland returned an invalid monitor inventory.") from exc
    if not isinstance(payload, list) or len(payload) > 16:
        raise HyprlandSettingsError("Hyprland returned an unsupported monitor inventory.")
    result = []
    seen = set()
    for entry in payload:
        if not isinstance(entry, dict):
            continue
        output = entry.get("name")
        if not isinstance(output, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,64}", output) or output in seen:
            continue
        disabled = entry.get("disabled", False)
        if not isinstance(disabled, bool):
            continue

        modes = []
        raw_modes = entry.get("availableModes", [])
        if isinstance(raw_modes, list):
            for candidate in raw_modes[:256]:
                try:
                    mode = normalize_monitor_mode(candidate)
                except HyprlandSettingsError:
                    continue
                if mode not in modes:
                    modes.append(mode)

        width, height = entry.get("width"), entry.get("height")
        refresh, scale = entry.get("refreshRate"), entry.get("scale")
        numeric_mode_valid = all(
            not isinstance(number, bool) and isinstance(number, (int, float))
            and math.isfinite(float(number))
            for number in (width, height, refresh)
        )
        current_mode = None
        if numeric_mode_valid:
            width_value, height_value, refresh_value = float(width), float(height), float(refresh)
            if (
                width_value.is_integer() and height_value.is_integer()
                and 320 <= width_value <= 16384 and 200 <= height_value <= 16384
                and 0 < refresh_value <= 1000
            ):
                current_mode = normalize_monitor_mode(
                    f"{int(width_value)}x{int(height_value)}@{refresh_value:.3f}"
                )

        # A disabled output can have zero current geometry while still advertising modes.
        # Use its first compositor-reported mode so it can be configured from the UI.
        if current_mode is None:
            if not disabled or not modes:
                continue
            current_mode = modes[0]
            match = re.fullmatch(r"([0-9]+)x([0-9]+)@([0-9]+(?:\.[0-9]+)?)", current_mode)
            if match is None:
                continue
            width_value, height_value, refresh_value = (
                float(match.group(1)), float(match.group(2)), float(match.group(3))
            )

        scale_valid = (
            not isinstance(scale, bool) and isinstance(scale, (int, float))
            and math.isfinite(float(scale)) and 0.5 <= float(scale) <= 3.0
        )
        if not scale_valid:
            if not disabled:
                continue
            scale_value = 1.0
        else:
            scale_value = float(scale)

        if current_mode not in modes:
            modes.insert(0, current_mode)
        x_value, y_value = entry.get("x", 0), entry.get("y", 0)
        result.append({
            "output": output,
            "enabled": not disabled,
            "width": int(width_value),
            "height": int(height_value),
            "refresh_rate": float(refresh_value),
            "scale": scale_value,
            "x": int(x_value) if isinstance(x_value, int) and not isinstance(x_value, bool) else 0,
            "y": int(y_value) if isinstance(y_value, int) and not isinstance(y_value, bool) else 0,
            "current_mode": current_mode,
            "available_modes": modes,
        })
        seen.add(output)
    return result

def get_connected_monitors() -> list[dict[str, object]]:
    # Include connected but inactive outputs so the editor can configure them too.
    return parse_monitor_inventory(_hyprctl(["-j", "monitors", "all"]))


def default_preferences() -> dict[str, object]:
    return {
        "layout": "dwindle",
        "gaps_in": 5,
        "gaps_out": 20,
        "border_size": 2,
        "rounding": 10,
        "active_opacity": 1.0,
        "inactive_opacity": 1.0,
        "animation_preset": "balanced",
        "animation_speed": 8,
        "monitors": [],
        "input": default_input_preferences(),
    }


def normalize_preferences(value: object) -> dict[str, object]:
    defaults = default_preferences()
    if not isinstance(value, dict) or set(value) != set(defaults):
        raise HyprlandSettingsError("Hyprland preferences contain missing or unknown fields.")
    result = dict(defaults)
    result.update(value)
    result["monitors"] = normalize_monitor_profiles(result["monitors"])
    result["input"] = normalize_input_preferences(result["input"])
    if result["layout"] not in LAYOUTS:
        raise HyprlandSettingsError("Choose the Dwindle or Master layout.")
    for name, minimum, maximum in (
        ("gaps_in", 0, 20),
        ("gaps_out", 0, 40),
        ("border_size", 0, 6),
        ("rounding", 0, 24),
    ):
        number = result[name]
        if isinstance(number, bool) or not isinstance(number, int) or not minimum <= number <= maximum:
            raise HyprlandSettingsError(
                f"{name.replace('_', ' ').title()} must be an integer between {minimum} and {maximum}."
            )
    if result["animation_preset"] not in ANIMATION_PRESETS:
        raise HyprlandSettingsError("Choose Balanced, Expressive or Reduced motion.")
    speed = result["animation_speed"]
    if isinstance(speed, bool) or not isinstance(speed, int) or not ANIMATION_SPEED_MIN <= speed <= ANIMATION_SPEED_MAX:
        raise HyprlandSettingsError(
            f"Animation duration must be between {ANIMATION_SPEED_MIN} and {ANIMATION_SPEED_MAX} (100 ms units)."
        )
    for name in ("active_opacity", "inactive_opacity"):
        number = result[name]
        if isinstance(number, bool) or not isinstance(number, (int, float)):
            raise HyprlandSettingsError(f"{name.replace('_', ' ').title()} must be a number.")
        number = float(number)
        if not math.isfinite(number) or not 0.60 <= number <= 1.00:
            raise HyprlandSettingsError(f"{name.replace('_', ' ').title()} must be between 0.60 and 1.00.")
        step = round((number - 0.60) / 0.05)
        quantized = round(0.60 + step * 0.05, 2)
        if not math.isclose(number, quantized, rel_tol=0.0, abs_tol=1e-7):
            raise HyprlandSettingsError(f"{name.replace('_', ' ').title()} must use 0.05 increments.")
        result[name] = quantized
    return result


def render_lua(value: object) -> bytes:
    preferences = normalize_preferences(value)
    # Interpolated strings come from a fixed enum; all other values are
    # bounded integers or finite opacity values. User text never becomes Lua.
    source = f'''-- Managed by Ouroboros Settings.
-- Generated from validated preferences. Do not edit while Settings is open.
hl.config({{
    general = {{
        layout = "{preferences["layout"]}",
        gaps_in = {preferences["gaps_in"]},
        gaps_out = {preferences["gaps_out"]},
        border_size = {preferences["border_size"]},
    }},
    decoration = {{
        rounding = {preferences["rounding"]},
        active_opacity = {preferences["active_opacity"]:.2f},
        inactive_opacity = {preferences["inactive_opacity"]:.2f},
    }},
}})
'''
    input_preferences = preferences["input"]
    source += f"""
-- Validated pointer and touchpad preferences from Hyprland Studio.
hl.config({{
    input = {{
        sensitivity = {input_preferences["sensitivity"]:.2f},
        accel_profile = "{input_preferences["accel_profile"]}",
        left_handed = {str(input_preferences["left_handed"]).lower()},
        touchpad = {{
            natural_scroll = {str(input_preferences["touchpad_natural_scroll"]).lower()},
            tap_to_click = {str(input_preferences["tap_to_click"]).lower()},
            disable_while_typing = {str(input_preferences["disable_while_typing"]).lower()},
        }},
    }},
}})
"""
    for monitor in preferences["monitors"]:
        source += f"""
-- Saved display profile for {monitor["output"]}.
hl.monitor({{
    output = "{monitor["output"]}",
    mode = "{monitor["mode"]}",
    position = "{monitor["position"]}",
    scale = {monitor["scale"]:.2f},
}})
"""
    preset = preferences["animation_preset"]
    if preset == "reduced_motion":
        source += """
-- Reduced Motion disables the global animation tree.
hl.animation({ leaf = "global", enabled = false })
"""
    else:
        source += f"""
-- Shared, fixed easing curve. Speed is measured in 100 ms units.
hl.curve("studioEase", {{
    type = "bezier",
    points = {{{{0.25, 0.1}}, {{0.25, 1.0}}}},
}})
hl.animation({{
    leaf = "global",
    enabled = true,
    speed = {preferences["animation_speed"]},
    bezier = "studioEase",
}})
"""
        if preset == "expressive":
            source += f"""
-- Curated expressive styles; arbitrary style strings are never accepted.
hl.animation({{
    leaf = "windows",
    enabled = true,
    speed = {preferences["animation_speed"]},
    bezier = "studioEase",
    style = "popin 85%",
}})
hl.animation({{
    leaf = "workspaces",
    enabled = true,
    speed = {preferences["animation_speed"]},
    bezier = "studioEase",
    style = "slidefade 12%",
}})
"""
    return source.encode("utf-8")


def render_runtime_opacity_lua(value: object) -> str:
    """Build a minimal live Lua update for the two exposed window opacities."""
    preferences = normalize_preferences(value)
    return (
        "hl.config({ decoration = { "
        f"active_opacity = {preferences['active_opacity']:.2f}, "
        f"inactive_opacity = {preferences['inactive_opacity']:.2f}"
        " } })"
    )


def _home_path(home: Path | None = None) -> Path:
    try:
        resolved = (home if home is not None else Path.home()).resolve(strict=True)
    except OSError as exc:
        raise HyprlandSettingsError("The user's home directory is unavailable.") from exc
    if resolved == PROTECTED or PROTECTED in resolved.parents:
        raise HyprlandSettingsError("Refusing to use the protected /mnt/storage path.")
    return resolved


def _safe_path(path: Path, home: Path) -> Path:
    absolute = Path(os.path.abspath(os.fspath(path)))
    if absolute == PROTECTED or PROTECTED in absolute.parents:
        raise HyprlandSettingsError("Refusing to access or modify the protected /mnt/storage path.")
    if absolute == home or home not in absolute.parents:
        raise HyprlandSettingsError("Refusing a Hyprland Studio path outside the user's home.")
    current = home
    parts = absolute.relative_to(home).parts
    for index, component in enumerate(parts):
        current = current / component
        if current.is_symlink():
            raise HyprlandSettingsError("Refusing a symlink in the Hyprland Studio settings path.")
        if index < len(parts) - 1 and current.exists() and not current.is_dir():
            raise HyprlandSettingsError("A Hyprland Studio parent path is not a directory.")
    resolved = absolute.resolve(strict=False)
    if resolved == PROTECTED or PROTECTED in resolved.parents:
        raise HyprlandSettingsError("Refusing to access or modify the protected /mnt/storage path.")
    if resolved == home or home not in resolved.parents:
        raise HyprlandSettingsError("Refusing a Hyprland Studio path outside the user's home.")
    return absolute


def _paths(home: Path) -> tuple[Path, Path]:
    config_value = os.environ.get("XDG_CONFIG_HOME")
    config_home = Path(config_value) if config_value else home / ".config"
    if not config_home.is_absolute():
        raise HyprlandSettingsError("XDG_CONFIG_HOME must be an absolute path.")
    config_home = _safe_path(config_home, home)
    module_path = _safe_path(
        config_home / "hypr" / "arch-hyprland-desktop" / "studio.lua", home
    )
    state_path = _safe_path(
        config_home / "arch-hyprland-desktop" / "hyprland-studio.json", home
    )
    return module_path, state_path


def _read_regular(path: Path) -> bytes | None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise HyprlandSettingsError(f"Could not inspect {path.name}.") from exc
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise HyprlandSettingsError(f"Refusing to read a symlink or non-regular file: {path.name}.")
    try:
        return path.read_bytes()
    except OSError as exc:
        raise HyprlandSettingsError(f"Could not read {path.name}.") from exc


def load_preferences(home: Path | None = None) -> dict[str, object]:
    current_home = _home_path(home)
    _module, state_path = _paths(current_home)
    raw = _read_regular(state_path)
    if raw is None:
        return default_preferences()
    try:
        state = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise HyprlandSettingsError("Saved Hyprland preferences are invalid; no settings were changed.") from exc
    if not isinstance(state, dict) or state.get("schema") not in {1, 2, 3}:
        raise HyprlandSettingsError("Saved Hyprland preferences use an unsupported schema.")
    schema = state["schema"]
    payload = {key: item for key, item in state.items() if key != "schema"}
    if schema == 1 and set(payload) == LEGACY_FIELDS:
        migrated = default_preferences()
        migrated.update(payload)
        payload = migrated
    elif schema == 2:
        legacy_fields = set(default_preferences()) - {"monitors", "input"}
        if set(payload) != legacy_fields:
            raise HyprlandSettingsError("Saved schema-2 Hyprland preferences are incomplete.")
        migrated = default_preferences()
        migrated.update(payload)
        payload = migrated
    return normalize_preferences(payload)


def _backup_name(path: Path) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    candidate = path.with_name(f"{path.name}.backup.{stamp}")
    index = 0
    while candidate.exists() or candidate.is_symlink():
        index += 1
        candidate = path.with_name(f"{path.name}.backup.{stamp}.{index}")
    return candidate


def _fsync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _atomic_write(path: Path, data: bytes, mode: int, home: Path) -> None:
    _safe_path(path, home)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise HyprlandSettingsError(f"Refusing to replace an unsafe file: {path.name}.")
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
        _fsync_directory(path.parent)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def _publish(
    files: dict[Path, tuple[bytes, int]], home: Path
) -> tuple[tuple[Path, ...], dict[Path, tuple[bytes | None, int]]]:
    snapshots: dict[Path, tuple[bytes | None, int]] = {}
    backups: list[Path] = []
    staged: dict[Path, Path] = {}
    for path in files:
        _safe_path(path, home)
        original = _read_regular(path)
        mode = stat.S_IMODE(path.stat().st_mode) if original is not None else files[path][1]
        if original is not None:
            backup = _backup_name(path)
            shutil.copy2(path, backup)
            backups.append(backup)
        snapshots[path] = (original, mode)
    try:
        for path, (data, mode) in files.items():
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.chmod(temporary, mode)
            staged[path] = Path(temporary)
        published: list[Path] = []
        try:
            for path, temporary in staged.items():
                os.replace(temporary, path)
                published.append(path)
                _fsync_directory(path.parent)
        except Exception:
            for path in reversed(published):
                original, mode = snapshots[path]
                if original is None:
                    try:
                        path.unlink()
                        _fsync_directory(path.parent)
                    except FileNotFoundError:
                        pass
                else:
                    _atomic_write(path, original, mode, home)
            raise
    finally:
        for temporary in staged.values():
            try:
                temporary.unlink()
            except FileNotFoundError:
                pass
    return tuple(backups), snapshots


def _restore(
    snapshots: dict[Path, tuple[bytes | None, int]], home: Path
) -> None:
    for path, (original, mode) in reversed(tuple(snapshots.items())):
        if original is None:
            try:
                path.unlink()
                _fsync_directory(path.parent)
            except FileNotFoundError:
                pass
        else:
            _atomic_write(path, original, mode, home)


def _hyprctl(arguments: list[str]) -> str:
    executable = shutil.which("hyprctl", path="/usr/bin:/bin")
    if not executable:
        raise HyprlandSettingsError("hyprctl is unavailable; open Settings inside the active Hyprland session.")
    inherited = (
        "HOME",
        "XDG_RUNTIME_DIR",
        "WAYLAND_DISPLAY",
        "HYPRLAND_INSTANCE_SIGNATURE",
        "XDG_CONFIG_HOME",
    )
    environment = {key: os.environ[key] for key in inherited if key in os.environ}
    environment.update({"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"})
    try:
        result = subprocess.run(
            [executable, *arguments],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=8,
            check=False,
            shell=False,
            env=environment,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise HyprlandSettingsError("Hyprland did not respond to the configuration request.") from exc
    if result.returncode != 0:
        message = result.stderr.strip() or result.stdout.strip() or "unknown hyprctl error"
        raise HyprlandSettingsError(f"Hyprland rejected the request: {message[:240]}")
    return result.stdout.strip()


def _css_gaps_match(value: object, target: int) -> bool:
    """Compare Hyprland 0.57 css_gaps output with a uniform Studio gap value."""
    if not isinstance(value, str):
        return False
    try:
        parts = [float(part) for part in value.split()]
    except (ValueError, OverflowError):
        return False
    if len(parts) == 1:
        normalized = parts * 4
    elif len(parts) == 2:
        normalized = [parts[0], parts[1], parts[0], parts[1]]
    elif len(parts) == 3:
        normalized = [parts[0], parts[1], parts[2], parts[1]]
    elif len(parts) == 4:
        normalized = parts
    else:
        return False
    return all(
        math.isclose(part, float(target), rel_tol=0.0, abs_tol=1e-4)
        for part in normalized
    )


def wait_for_monitor_profiles(
    profiles: list[dict[str, object]],
    timeout_seconds: float = 8.0,
    poll_interval: float = 0.15,
) -> None:
    """Wait for Hyprland to finish applying monitor modes before verifying them.

    A successful config reload can return while DRM/KMS is still switching the
    output. Reading the previous mode immediately can trigger a false rollback
    (and a visible black-screen flash). Poll only the compositor's read-only
    monitor inventory and accept the transaction once every requested output
    reports its expected enabled state, resolution, refresh rate and scale.
    """
    if not profiles:
        return
    if (
        isinstance(timeout_seconds, bool)
        or not isinstance(timeout_seconds, (int, float))
        or not math.isfinite(float(timeout_seconds))
        or timeout_seconds < 0
        or isinstance(poll_interval, bool)
        or not isinstance(poll_interval, (int, float))
        or not math.isfinite(float(poll_interval))
        or poll_interval <= 0
    ):
        raise HyprlandSettingsError("Monitor verification timing values are invalid.")

    deadline = time.monotonic() + float(timeout_seconds)
    last_problem = "Hyprland has not reported the requested monitor state yet."
    while True:
        try:
            connected = {item["output"]: item for item in get_connected_monitors()}
            problems = []
            for profile in profiles:
                output = profile["output"]
                active = connected.get(output)
                if active is None:
                    problems.append(f"output {output} is not currently reported")
                    continue
                if not active["enabled"]:
                    problems.append(f"output {output} is still disabled")
                    continue
                match = re.fullmatch(
                    r"([0-9]+)x([0-9]+)@([0-9]+(?:\.[0-9]+)?)",
                    profile["mode"],
                )
                if match is None:
                    problems.append(f"requested mode for {output} is invalid")
                    continue
                width, height, refresh = int(match.group(1)), int(match.group(2)), float(match.group(3))
                if active["width"] != width or active["height"] != height:
                    problems.append(
                        f"{output} reports {active['width']}x{active['height']}, expected {width}x{height}"
                    )
                    continue
                if not math.isclose(
                    float(active["refresh_rate"]), refresh, rel_tol=0.0, abs_tol=0.15
                ):
                    problems.append(
                        f"{output} reports {active['refresh_rate']:.3f} Hz, expected {refresh:.3f} Hz"
                    )
                    continue
                if not math.isclose(
                    float(active["scale"]), float(profile["scale"]), rel_tol=0.0, abs_tol=0.01
                ):
                    problems.append(
                        f"{output} reports scale {active['scale']:.2f}, expected {float(profile['scale']):.2f}"
                    )
            if not problems:
                return
            last_problem = "; ".join(problems)
        except (HyprlandSettingsError, OSError, ValueError, TypeError) as exc:
            last_problem = str(exc) or type(exc).__name__

        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise HyprlandSettingsError(
                f"Hyprland did not settle into the requested display mode within "
                f"{float(timeout_seconds):.1f} seconds: {last_problem}."
            )
        time.sleep(min(float(poll_interval), remaining))


def reload_and_verify(value: object) -> None:
    preferences = normalize_preferences(value)
    _hyprctl(["reload"])
    # Re-apply opacity after the full config has reloaded. This makes the
    # live effect explicit even when another later-loaded module sets other
    # decoration values; the same values remain persisted in studio.lua.
    _hyprctl(["eval", render_runtime_opacity_lua(preferences)])
    expected = {
        "general.layout": ("str", preferences["layout"]),
        "general.gaps_in": ("css", preferences["gaps_in"]),
        "general.gaps_out": ("css", preferences["gaps_out"]),
        "general.border_size": ("int", preferences["border_size"]),
        "decoration.rounding": ("int", preferences["rounding"]),
        "decoration.active_opacity": ("float", preferences["active_opacity"]),
        "decoration.inactive_opacity": ("float", preferences["inactive_opacity"]),
    }
    input_preferences = preferences["input"]
    expected.update({
        "input.sensitivity": ("float", input_preferences["sensitivity"]),
        "input.accel_profile": ("str", input_preferences["accel_profile"]),
        "input.left_handed": ("int", int(input_preferences["left_handed"])),
        "input.touchpad.natural_scroll": ("int", int(input_preferences["touchpad_natural_scroll"])),
        "input.touchpad.tap_to_click": ("int", int(input_preferences["tap_to_click"])),
        "input.touchpad.disable_while_typing": ("int", int(input_preferences["disable_while_typing"])),
    })
    for option, (kind, target) in expected.items():
        try:
            actual_data = json.loads(_hyprctl(["-j", "getoption", option]))
        except (json.JSONDecodeError, TypeError) as exc:
            raise HyprlandSettingsError(f"Could not verify the active Hyprland option: {option}.") from exc
        if not isinstance(actual_data, dict):
            raise HyprlandSettingsError(f"Hyprland returned an invalid value for {option}.")
        actual = actual_data.get(kind)
        if kind == "float":
            try:
                matches = math.isclose(float(actual), float(target), rel_tol=0.0, abs_tol=1e-4)
            except (TypeError, ValueError):
                matches = False
        elif kind == "css":
            matches = _css_gaps_match(actual, target)
        else:
            matches = actual == target
        if not matches:
            raise HyprlandSettingsError(
                f"Hyprland reloaded but {option} did not match the selected value."
            )

    if preferences["monitors"]:
        wait_for_monitor_profiles(preferences["monitors"])


def apply_settings(
    value: object,
    home: Path | None = None,
    reload: bool = True,
) -> dict[str, object]:
    if os.geteuid() == 0:
        raise HyprlandSettingsError("Run Hyprland Studio as the normal desktop user, never as root.")
    current_home = _home_path(home)
    preferences = normalize_preferences(value)
    module_path, state_path = _paths(current_home)
    state = {"schema": 3, **preferences}
    state_bytes = (json.dumps(state, indent=2, sort_keys=True) + "\n").encode("utf-8")
    backups, snapshots = _publish(
        {
            module_path: (render_lua(preferences), 0o600),
            state_path: (state_bytes, 0o600),
        },
        current_home,
    )
    reloaded = False
    if reload:
        try:
            reload_and_verify(preferences)
            reloaded = True
        except Exception as exc:
            rollback_error = None
            try:
                _restore(snapshots, current_home)
                _hyprctl(["reload"])
            except Exception as rollback_exc:
                rollback_error = rollback_exc
            message = f"Hyprland settings were rejected; the previous files were restored. Cause: {exc}"
            if rollback_error is not None:
                message += f" Reload after rollback also failed: {rollback_error}"
            raise HyprlandSettingsError(message) from exc
    return {
        "preferences": preferences,
        "module": str(module_path),
        "state": str(state_path),
        "backups": tuple(str(path) for path in backups),
        "reloaded": reloaded,
    }
