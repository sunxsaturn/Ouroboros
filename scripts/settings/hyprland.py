"""Bounded Hyprland Studio preferences and transactional Lua-module apply."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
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
    }


def normalize_preferences(value: object) -> dict[str, object]:
    defaults = default_preferences()
    if not isinstance(value, dict) or set(value) != set(defaults):
        raise HyprlandSettingsError("Hyprland preferences contain missing or unknown fields.")
    result = dict(defaults)
    result.update(value)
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
    if not isinstance(state, dict) or state.get("schema") not in {1, 2}:
        raise HyprlandSettingsError("Saved Hyprland preferences use an unsupported schema.")
    schema = state["schema"]
    payload = {key: item for key, item in state.items() if key != "schema"}
    if schema == 1 and set(payload) == LEGACY_FIELDS:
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
    state = {"schema": 2, **preferences}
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
            message = "Hyprland settings were rejected; the previous files were restored."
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
