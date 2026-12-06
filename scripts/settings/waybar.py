"""Validated, user-local Waybar preferences and transactional rendering."""
from __future__ import annotations

import colorsys
import json
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import tempfile
from datetime import datetime, timezone
from typing import Iterable

from . import appearance

THEMES = ("system", "light", "dark")
POSITIONS = ("top", "bottom", "left", "right")
ICON_STYLES = ("text", "nerd")
SURFACE_STYLES = ("capsule", "minimal", "flat", "translucent", "islands", "outline", "compact")
CLOCK_FORMATS = ("compact_24", "standard_24", "standard_12", "long_24")
MODULE_KEYS = (
    "launcher", "workspaces", "window", "clock", "media", "cpu", "memory",
    "temperature", "disk", "network", "bluetooth", "audio", "notifications",
    "language", "idle", "updates", "tray",
)
MODULE_IDS = {
    "launcher": "custom/launcher",
    "workspaces": "hyprland/workspaces",
    "window": "hyprland/window",
    "clock": "clock",
    "media": "mpris",
    "cpu": "cpu",
    "memory": "memory",
    "temperature": "temperature",
    "disk": "disk",
    "network": "network",
    "bluetooth": "bluetooth",
    "audio": "custom/audio",
    "notifications": "custom/notifications",
    "language": "hyprland/language",
    "idle": "idle_inhibitor",
    "updates": "custom/updates",
    "tray": "tray",
}
MODULE_ZONES = ("left", "center", "right")
MODULE_ORDER_PRESETS = {
    "project": (
        "launcher", "workspaces", "window", "clock", "media",
        "cpu", "memory", "temperature", "disk", "network", "bluetooth",
        "audio", "notifications", "language", "idle", "updates", "tray",
    ),
    "audio_first": (
        "launcher", "workspaces", "window", "clock", "audio", "network",
        "bluetooth", "media", "cpu", "memory", "temperature", "disk",
        "notifications", "language", "idle", "updates", "tray",
    ),
    "metrics_first": (
        "launcher", "workspaces", "window", "cpu", "memory", "temperature",
        "disk", "clock", "network", "bluetooth", "media", "audio",
        "notifications", "language", "idle", "updates", "tray",
    ),
    "tray_first": (
        "launcher", "workspaces", "window", "clock", "tray", "audio",
        "network", "bluetooth", "cpu", "memory", "temperature", "disk",
        "media", "notifications", "language", "idle", "updates",
    ),
}
LAYOUT_PRESETS = ("balanced", "compact", "metrics", "minimal")
OPTIONAL_MODULES = tuple(key for key in MODULE_KEYS if key not in {"workspaces", "clock", "audio"})
FONT_CANDIDATES = (
    "Noto Sans",
    "Noto Sans Mono",
    "DejaVu Sans",
    "DejaVu Sans Mono",
    "Liberation Sans",
    "Liberation Mono",
    "Cantarell",
    "Inter",
)
NERD_FONT_CANDIDATES = ("Symbols Nerd Font", "Symbols Nerd Font Mono")


class WaybarSettingsError(RuntimeError):
    """A Waybar setting could not be safely loaded or applied."""


def default_preferences() -> dict[str, object]:
    return {
        "theme": "system",
        "position": "top",
        "thickness": 56,
        "spacing": 6,
        "font_family": "Noto Sans",
        "font_size": 13,
        "icon_style": "text",
        "surface_style": "capsule",
        "clock_format": "standard_24",
        "module_padding": 10,
        "corner_radius": 8,
        "module_order": "project",
        "module_sequence": list(MODULE_ORDER_PRESETS["project"]),
        "module_positions": {
            "launcher": "left",
            "workspaces": "left",
            "window": "left",
            "clock": "center",
            "media": "center",
            "cpu": "right",
            "memory": "right",
            "temperature": "right",
            "disk": "right",
            "network": "right",
            "bluetooth": "right",
            "audio": "right",
            "notifications": "right",
            "language": "right",
            "idle": "right",
            "updates": "right",
            "tray": "right",
        },
    }


def apply_layout_preset(name: str, current: object | None = None) -> dict[str, object]:
    """Load a curated, hardware-aware module layout without losing user styling."""
    if name not in LAYOUT_PRESETS:
        raise WaybarSettingsError("Choose Balanced, Compact, Metrics or Minimal.")
    value = default_preferences() if current is None else dict(current)
    if not isinstance(value, dict):
        raise WaybarSettingsError("Current Waybar preferences are invalid.")
    presets = {
        "balanced": {
            "thickness": 56, "spacing": 6, "module_padding": 8, "corner_radius": 8,
            "module_order": "project",
            "positions": default_preferences()["module_positions"],
        },
        "compact": {
            "thickness": 56, "spacing": 3, "module_padding": 5, "corner_radius": 6,
            "module_order": "audio_first",
            "positions": {
                "launcher": "left", "workspaces": "left", "window": "hidden",
                "clock": "center", "media": "hidden", "cpu": "hidden",
                "memory": "hidden", "temperature": "hidden", "disk": "hidden",
                "network": "right", "bluetooth": "hidden", "audio": "right",
                "notifications": "right", "language": "hidden", "idle": "hidden",
                "updates": "right", "tray": "right",
            },
        },
        "metrics": {
            "thickness": 60, "spacing": 8, "module_padding": 10, "corner_radius": 10,
            "module_order": "metrics_first",
            "positions": {
                "launcher": "left", "workspaces": "left", "window": "hidden",
                "clock": "center", "media": "hidden", "cpu": "right",
                "memory": "right", "temperature": "right", "disk": "right",
                "network": "right", "bluetooth": "right", "audio": "right",
                "notifications": "right", "language": "hidden", "idle": "hidden",
                "updates": "right", "tray": "right",
            },
        },
        "minimal": {
            "thickness": 56, "spacing": 4, "module_padding": 6, "corner_radius": 6,
            "module_order": "audio_first",
            "positions": {
                "launcher": "left", "workspaces": "left", "window": "hidden",
                "clock": "center", "media": "hidden", "cpu": "hidden",
                "memory": "hidden", "temperature": "hidden", "disk": "hidden",
                "network": "hidden", "bluetooth": "hidden", "audio": "right",
                "notifications": "hidden", "language": "hidden", "idle": "hidden",
                "updates": "right", "tray": "hidden",
            },
        },
    }
    selected = presets[name]
    for key in ("thickness", "spacing", "module_padding", "corner_radius", "module_order"):
        value[key] = selected[key]
    value["module_sequence"] = list(MODULE_ORDER_PRESETS[selected["module_order"]])
    value["module_positions"] = dict(selected["positions"])
    return value


def available_fonts() -> tuple[str, ...]:
    """Return a short curated list intersected with actual installed families."""
    executable = shutil.which("fc-list", path="/usr/bin:/bin")
    if not executable:
        return ()
    try:
        result = subprocess.run(
            [executable, "--format", "%{family}\n"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
            shell=False,
            env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
        )
    except (OSError, subprocess.TimeoutExpired):
        return ()
    if result.returncode != 0:
        return ()
    installed = {
        family.strip()
        for line in result.stdout.splitlines()
        for family in line.split(",")
        if family.strip()
    }
    return tuple(font for font in FONT_CANDIDATES if font in installed)


def available_nerd_font() -> str | None:
    executable = shutil.which("fc-list", path="/usr/bin:/bin")
    if not executable:
        return None
    try:
        result = subprocess.run(
            [executable, "--format", "%{family}\n"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
            shell=False,
            env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    installed = {
        family.strip()
        for line in result.stdout.splitlines()
        for family in line.split(",")
        if family.strip()
    }
    return next((font for font in NERD_FONT_CANDIDATES if font in installed), None)


def normalize_preferences(
    value: object,
    fonts: Iterable[str] | None = None,
    nerd_font: str | None = None,
) -> dict[str, object]:
    if not isinstance(value, dict):
        raise WaybarSettingsError("Waybar preferences must be a JSON object.")
    defaults = default_preferences()
    if set(value) != set(defaults):
        raise WaybarSettingsError("Waybar preferences contain missing or unknown fields.")
    installed_fonts = tuple(available_fonts() if fonts is None else fonts)
    selected_font = value.get("font_family")
    if not installed_fonts:
        raise WaybarSettingsError("No supported installed font was found by fontconfig.")
    if not isinstance(selected_font, str) or selected_font not in installed_fonts:
        raise WaybarSettingsError("Choose a font from the installed-font list.")
    theme = value.get("theme")
    position = value.get("position")
    icon_style = value.get("icon_style")
    surface_style = value.get("surface_style")
    clock_format = value.get("clock_format")
    module_positions = value.get("module_positions")
    if value.get("module_order") not in (*MODULE_ORDER_PRESETS, "custom"):
        raise WaybarSettingsError("Choose a supported module order preset.")
    module_sequence = value.get("module_sequence")
    if (
        not isinstance(module_sequence, list)
        or len(module_sequence) != len(MODULE_KEYS)
        or any(not isinstance(key, str) for key in module_sequence)
        or set(module_sequence) != set(MODULE_KEYS)
    ):
        raise WaybarSettingsError("Custom module order must contain every supported module exactly once.")
    if value["module_order"] != "custom" and module_sequence != list(MODULE_ORDER_PRESETS[value["module_order"]]):
        raise WaybarSettingsError("The selected ordering profile and module sequence do not match.")
    if theme not in THEMES:
        raise WaybarSettingsError("Theme must be System, Light or Dark.")
    if position not in POSITIONS:
        raise WaybarSettingsError("Position must be Top, Bottom, Left or Right.")
    if icon_style not in ICON_STYLES:
        raise WaybarSettingsError("Icon style must be Text or Nerd Font.")
    if surface_style not in SURFACE_STYLES:
        raise WaybarSettingsError("Choose Capsule, Minimal, Flat, Translucent, Islands, Outline or Compact for the Waybar surface style.")
    if icon_style == "nerd" and nerd_font is None:
        raise WaybarSettingsError("Nerd Font icons are unavailable; install a Symbols Nerd Font first.")
    if clock_format not in CLOCK_FORMATS:
        raise WaybarSettingsError("Choose a supported clock format.")
    if not isinstance(module_positions, dict) or set(module_positions) != set(MODULE_KEYS):
        raise WaybarSettingsError("Module placement must define each supported module exactly once.")
    normalized: dict[str, object] = dict(defaults)
    normalized.update(value)
    normalized_positions = {}
    for key in MODULE_KEYS:
        zone = module_positions.get(key)
        allowed = (*MODULE_ZONES, "hidden") if key in OPTIONAL_MODULES else MODULE_ZONES
        if zone not in allowed:
            raise WaybarSettingsError(f"Choose a valid location for the {key} module.")
        normalized_positions[key] = zone
    normalized["module_positions"] = normalized_positions
    normalized["module_sequence"] = list(module_sequence)
    for name, minimum, maximum in (
        ("thickness", 56, 80),
        ("spacing", 0, 32),
        ("font_size", 9, 24),
        ("module_padding", 0, 24),
        ("corner_radius", 0, 24),
    ):
        number = normalized[name]
        if isinstance(number, bool) or not isinstance(number, int) or not minimum <= number <= maximum:
            raise WaybarSettingsError(f"{name.replace('_', ' ').title()} must be between {minimum} and {maximum}.")
    if not re.fullmatch(r"[A-Za-z0-9 ]+", selected_font):
        raise WaybarSettingsError("The selected font name contains unsupported characters.")
    return normalized


def move_module(
    sequence: object,
    positions: object,
    module_key: str,
    direction: int,
) -> list[str]:
    """Move a managed module one step within its current visible group."""
    if (
        not isinstance(sequence, list)
        or len(sequence) != len(MODULE_KEYS)
        or any(not isinstance(key, str) for key in sequence)
        or set(sequence) != set(MODULE_KEYS)
    ):
        raise WaybarSettingsError("Custom module order is invalid.")
    if not isinstance(positions, dict) or set(positions) != set(MODULE_KEYS):
        raise WaybarSettingsError("Module placement is invalid.")
    if module_key not in MODULE_KEYS:
        raise WaybarSettingsError("Choose a supported module to reorder.")
    if direction not in (-1, 1):
        raise WaybarSettingsError("Choose Move earlier or Move later.")
    zone = positions[module_key]
    if zone == "hidden":
        raise WaybarSettingsError("Hidden modules cannot be reordered; make the module visible first.")
    if zone not in MODULE_ZONES:
        raise WaybarSettingsError("The selected module has an invalid group.")
    group = [key for key in sequence if positions[key] == zone]
    current = group.index(module_key)
    target = current + direction
    if target < 0 or target >= len(group):
        return list(sequence)
    result = list(sequence)
    first = result.index(group[current])
    second = result.index(group[target])
    result[first], result[second] = result[second], result[first]
    return result


def _home_path(home: Path | None = None) -> Path:
    try:
        value = home if home is not None else Path.home()
        resolved = value.resolve(strict=True)
    except OSError as exc:
        raise WaybarSettingsError("The user's home directory is unavailable.") from exc
    return resolved


def _safe_path(path: Path, home: Path) -> Path:
    absolute = Path(os.path.abspath(os.fspath(path)))
    if absolute == home or home not in absolute.parents:
        raise WaybarSettingsError("Refusing a Waybar settings path outside the user's home.")
    current = home
    for component in absolute.relative_to(home).parts:
        current = current / component
        if current.is_symlink():
            raise WaybarSettingsError("Refusing a symlink in the Waybar settings path.")
    resolved = absolute.resolve(strict=False)
    if resolved == home or home not in resolved.parents:
        raise WaybarSettingsError("Refusing a Waybar settings path outside the user's home.")
    return absolute


def _paths(home: Path) -> tuple[Path, Path, Path]:
    config_value = os.environ.get("XDG_CONFIG_HOME")
    config_home = Path(config_value) if config_value else home / ".config"
    if not config_home.is_absolute():
        raise WaybarSettingsError("XDG_CONFIG_HOME must be an absolute path.")
    config_home = _safe_path(config_home, home)
    waybar_root = _safe_path(config_home / "waybar", home)
    state_root = _safe_path(config_home / "arch-hyprland-desktop", home)
    return (
        waybar_root / "config.jsonc",
        waybar_root / "style.css",
        state_root / "waybar.json",
    )


def _read_regular(path: Path) -> bytes | None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise WaybarSettingsError(f"Could not inspect {path.name}.") from exc
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise WaybarSettingsError(f"Refusing to read a symlink or non-regular file: {path.name}.")
    try:
        return path.read_bytes()
    except OSError as exc:
        raise WaybarSettingsError(f"Could not read {path.name}.") from exc


def _preferences_from_existing_config(
    config_path: Path,
    fonts: Iterable[str] | None = None,
) -> dict[str, object]:
    """Infer supported layout preferences from a user's existing Waybar config.

    This migration is deliberately read-only. It keeps pre-existing placement,
    ordering, panel geometry and unmanaged modules before a style is changed.
    """
    preferences = default_preferences()
    if fonts is not None:
        available = tuple(fonts)
        if available and preferences["font_family"] not in available:
            preferences["font_family"] = available[0]
    raw = _read_regular(config_path)
    if raw is None:
        return preferences
    try:
        config = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        # JSONC or custom syntax is not rewritten; Settings remains usable with
        # defaults, while the ordinary layout writer continues to fail closed.
        return preferences
    if not isinstance(config, dict):
        return preferences

    position = config.get("position")
    if position in POSITIONS:
        preferences["position"] = position
        dimension = "width" if position in {"left", "right"} else "height"
        thickness = config.get(dimension)
        if isinstance(thickness, int) and not isinstance(thickness, bool) and 24 <= thickness <= 80:
            preferences["thickness"] = max(56, thickness)
    spacing = config.get("spacing")
    if isinstance(spacing, int) and not isinstance(spacing, bool) and 0 <= spacing <= 32:
        preferences["spacing"] = spacing

    reverse = {module_id: key for key, module_id in MODULE_IDS.items()}
    sections = ("modules-left", "modules-center", "modules-right")
    sequence: list[str] = []
    positions = dict(preferences["module_positions"])
    for section, zone in zip(sections, MODULE_ZONES):
        entries = config.get(section, [])
        if not isinstance(entries, list):
            continue
        for module_id in entries:
            key = reverse.get(module_id) if isinstance(module_id, str) else None
            if key is None:
                continue
            if key not in sequence:
                sequence.append(key)
                positions[key] = zone
    for key in OPTIONAL_MODULES:
        if key not in sequence:
            positions[key] = "hidden"
    for key in MODULE_KEYS:
        if key not in sequence:
            sequence.append(key)
    preferences["module_sequence"] = sequence
    preferences["module_positions"] = positions
    matched = next(
        (name for name, preset in MODULE_ORDER_PRESETS.items() if list(preset) == sequence),
        None,
    )
    preferences["module_order"] = matched or "custom"
    return preferences


def load_preferences(
    home: Path | None = None,
    fonts: Iterable[str] | None = None,
    nerd_font: str | None = None,
) -> dict[str, object]:
    """Load schema 9 preferences and migrate earlier layouts safely."""
    current_home = _home_path(home)
    config_path, _style, state_path = _paths(current_home)
    raw = _read_regular(state_path)
    if raw is None:
        inferred = _preferences_from_existing_config(config_path, fonts)
        return normalize_preferences(inferred, fonts, nerd_font)
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise WaybarSettingsError("Saved Waybar preferences are invalid; no settings were changed.") from exc
    if not isinstance(value, dict) or value.get("schema") not in {1, 2, 3, 4, 5, 6, 7, 8, 9}:
        raise WaybarSettingsError("Saved Waybar preferences use an unsupported schema.")
    schema = value["schema"]
    payload = {key: item for key, item in value.items() if key != "schema"}
    if schema == 9:
        return normalize_preferences(payload, fonts, nerd_font)

    migrated = default_preferences()
    for key in (
        "theme", "position", "thickness", "spacing", "font_family", "font_size",
        "icon_style", "surface_style", "clock_format", "module_padding", "corner_radius",
    ):
        if key in payload:
            migrated[key] = payload[key]

    old_positions = payload.get("module_positions")
    if isinstance(old_positions, dict):
        for key in MODULE_KEYS:
            if key in old_positions:
                migrated["module_positions"][key] = old_positions[key]
    elif schema == 1:
        migrated["module_positions"]["cpu"] = "right" if payload.get("show_cpu", True) else "hidden"
        migrated["module_positions"]["memory"] = "right" if payload.get("show_memory", True) else "hidden"
        migrated["module_positions"]["tray"] = "right" if payload.get("show_tray", True) else "hidden"

    # Older saved layouts may have a 24–40px panel that clips the Arcana
    # artwork. Preserve any larger user choice, but raise legacy sizes to the
    # minimum geometry required by the unified 44px icon layer.
    old_thickness = payload.get("thickness", migrated["thickness"])
    if isinstance(old_thickness, int) and not isinstance(old_thickness, bool):
        migrated["thickness"] = max(56, old_thickness)

    old_order = payload.get("module_order", "project")
    if old_order in MODULE_ORDER_PRESETS:
        migrated["module_order"] = old_order
        migrated["module_sequence"] = list(MODULE_ORDER_PRESETS[old_order])
    elif old_order == "custom" and isinstance(payload.get("module_sequence"), list):
        prior = [key for key in payload["module_sequence"] if isinstance(key, str) and key in MODULE_KEYS]
        sequence = list(dict.fromkeys(prior))
        sequence.extend(key for key in MODULE_ORDER_PRESETS["project"] if key not in sequence)
        migrated["module_order"] = "custom"
        migrated["module_sequence"] = sequence

    return normalize_preferences(migrated, fonts, nerd_font)


def _resolved_theme(theme: str) -> str:
    if theme in {"light", "dark"}:
        return theme
    try:
        mode = appearance.get_mode()
    except (appearance.AppearanceError, OSError, ValueError):
        mode = "system"
    if mode in {"light", "dark"}:
        return mode
    try:
        portal_mode = appearance.get_portal_color_scheme()
    except (appearance.AppearanceError, OSError, ValueError):
        portal_mode = None
    # XDG Settings portal: 1 = prefer dark, 2 = prefer light. If unavailable,
    # use a neutral dark preview rather than preventing Settings from opening.
    return "light" if portal_mode == 2 else "dark"


WAYBAR_ARCANA_ICON_FILES = {
    "#custom-launcher": "ouroboros-waybar-launcher.svg",
    "#custom-power-menu": "ouroboros-waybar-power.svg",
    "#window": "ouroboros-waybar-window.svg",
    "#mpris": "ouroboros-waybar-media.svg",
    "#cpu": "ouroboros-waybar-cpu.svg",
    "#memory": "ouroboros-waybar-memory.svg",
    "#temperature": "ouroboros-waybar-temperature.svg",
    "#disk": "ouroboros-waybar-disk.svg",
    "#network": "ouroboros-waybar-network.svg",
    "#bluetooth": "ouroboros-waybar-bluetooth.svg",
    "#custom-audio": "ouroboros-waybar-audio.svg",
    "#custom-notifications": "ouroboros-waybar-notifications.svg",
    "#language": "ouroboros-waybar-language.svg",
    "#idle_inhibitor": "ouroboros-waybar-idle.svg",
    "#custom-updates": "ouroboros-waybar-updates.svg",
}


def _arcana_waybar_icon_css(home: Path | None = None) -> str:
    """Use the recolorable Ouroboros Arcana SVGs for every Waybar symbol."""
    current_home = _home_path(home)
    data_value = os.environ.get("XDG_DATA_HOME")
    data_home = Path(data_value) if data_value else current_home / ".local" / "share"
    if not data_home.is_absolute():
        raise WaybarSettingsError("XDG_DATA_HOME must be absolute for Waybar Arcana icons.")
    data_home = _safe_path(data_home, current_home)
    status_root = _safe_path(
        data_home / "icons" / "Ouroboros-Arcana" / "scalable" / "status",
        current_home,
    )

    def image(name: str) -> str:
        return (status_root / name).as_uri()

    lines = [
        "\n/* Ouroboros Arcana: all Waybar symbols are real, wallpaper-recolored SVGs. */\n",
        "/* The clock remains typographic; every other built-in module uses Arcana art. */\n",
    ]
    for selector, filename in WAYBAR_ARCANA_ICON_FILES.items():
        lines.append(
            f"{selector} {{ background-image: url('{image(filename)}'); "
            "background-repeat: no-repeat; background-position: center; "
            "background-size: 52px 52px; min-width: 54px; min-height: 54px; margin-top: 1px; margin-bottom: 1px; "
            "padding-left: 1px; padding-right: 1px; font-size: 0; color: transparent; }\n"
        )
    lines.append(
        "#workspaces { margin-top: 2px; margin-bottom: 2px; padding-top: 1px; padding-bottom: 1px; }\n"
    )
    inactive = image("ouroboros-waybar-workspace-idle.svg")
    active = image("ouroboros-waybar-workspace-active.svg")
    lines.append(
        "#workspaces button { background-image: url('" + inactive + "'); "
        "background-repeat: no-repeat; background-position: center; "
        "background-size: 48px 48px; min-width: 50px; min-height: 50px; margin-top: 1px; margin-bottom: 1px; "
        "margin-left: 1px; margin-right: 1px; font-size: 0; color: transparent; padding-left: 1px; padding-right: 1px; }\n"
    )
    lines.append(
        "#workspaces button.focused, #workspaces button.active, #workspaces button.urgent { "
        "background-image: url('" + active + "'); }\n"
    )
    lines.append(
        "#custom-audio.muted, #custom-audio.audio-muted { "
        "background-image: url('" + image("audio-volume-muted.svg") + "'); }\n"
        "#network.disconnected { background-image: url('" + image("network-offline.svg") + "'); }\n"
        "#idle_inhibitor.activated { background-image: url('" + image("ouroboros-waybar-idle.svg") + "'); }\n"
    )
    return "".join(lines)


def _wallpaper_palette_css(
    palette: object,
    theme_mode: str | None = None,
    home: Path | None = None,
) -> str:
    """Render all Waybar accent colors from the active wallpaper, never a fixed hue."""
    if not isinstance(palette, dict) or palette.get("schema") != 1:
        return ""
    theme_mode = theme_mode or str(palette.get("mode", "dark"))
    if theme_mode not in {"light", "dark"}:
        return ""
    fallback_used = palette.get("fallback_used", False)
    if not isinstance(fallback_used, bool):
        return ""
    colors = {}
    for field in ("accent", "secondary"):
        value = palette.get(field)
        if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            return ""
        colors[field] = value

    def rgb(value: str) -> tuple[int, int, int]:
        return tuple(int(value[index:index + 2], 16) for index in (1, 3, 5))

    def luminance(value: tuple[int, int, int]) -> float:
        channels = []
        for channel in value:
            normalized = channel / 255
            channels.append(normalized / 12.92 if normalized <= 0.04045 else ((normalized + 0.055) / 1.055) ** 2.4)
        return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]

    def contrast(first: tuple[int, int, int], second: tuple[int, int, int]) -> float:
        high, low = sorted((luminance(first), luminance(second)), reverse=True)
        return (high + 0.05) / (low + 0.05)

    def blend(first: tuple[int, int, int], second: tuple[int, int, int], amount: float) -> tuple[int, int, int]:
        return tuple(round(left * (1 - amount) + right * amount) for left, right in zip(first, second))

    def hex_color(value: tuple[int, int, int]) -> str:
        return "#{:02x}{:02x}{:02x}".format(*value)

    accent = rgb(colors["accent"])
    secondary = rgb(colors["secondary"])
    warm_wallpaper = False
    primary_hue, primary_saturation, primary_brightness = colorsys.rgb_to_hsv(
        *(channel / 255 for channel in accent)
    )
    if primary_brightness < 0.22 or primary_brightness > 0.96:
        return ""
    for candidate in (accent, secondary):
        hue, saturation, _brightness = colorsys.rgb_to_hsv(
            *(channel / 255 for channel in candidate)
        )
        if saturation >= 0.24 and 15 <= hue * 360 < 75:
            warm_wallpaper = True
    if warm_wallpaper:
        # Forbidden yellow/orange/brown wallpapers use a neutral silver palette.
        # Icons still remain fully styled and readable; no warm accent leaks into
        # Waybar or causes the icon layer to disappear.
        accent, secondary = (176, 176, 176), (205, 205, 205)
        fallback_used = True
    elif primary_saturation < 0.24 and not fallback_used:
        return ""
    if fallback_used and any(max(color) - min(color) > 5 for color in (accent, secondary)):
        return ""

    background = (12, 12, 12) if theme_mode == "dark" else (246, 246, 246)
    foreground = (242, 242, 242) if theme_mode == "dark" else (18, 18, 18)
    nearblack = (8, 8, 8)
    surface = blend(background, accent, 0.14)
    border = blend(background, accent, 0.56)
    focus = accent if contrast(accent, background) >= 3.0 else blend(accent, foreground, 0.34)

    def readable_text(color: tuple[int, int, int]) -> str:
        if contrast(color, surface) >= 4.5:
            return hex_color(color)
        for step in range(1, 101):
            adjusted = blend(color, foreground, step / 100)
            if contrast(adjusted, surface) >= 4.5:
                return hex_color(adjusted)
        return hex_color(foreground)

    accent_text = readable_text(accent)
    secondary_text = readable_text(secondary)
    accent_foreground = hex_color(
        (255, 255, 255) if contrast((255, 255, 255), surface) >= contrast(nearblack, surface) else nearblack
    )
    return (
        "\n/* Active wallpaper palette: every symbolic Waybar icon follows this image. */\n"
        f"#workspaces {{ background: {hex_color(surface)}; border-color: {hex_color(border)}; }}\n"
        f"#workspaces button {{ color: {secondary_text}; border-color: transparent; }}\n"
        f"#workspaces button.focused {{ color: {accent_foreground}; background: {hex_color(surface)}; border-color: {hex_color(border)}; border-bottom-color: {hex_color(focus)}; }}\n"
        f"#workspaces button:hover {{ color: {accent_text}; background: {hex_color(surface)}; border-color: {hex_color(border)}; }}\n"
        f"#workspaces button.urgent {{ color: {accent_text}; border-color: {hex_color(border)}; }}\n"
        f"#custom-launcher, #custom-power-menu, #custom-updates {{ color: {accent_text}; background: {hex_color(surface)}; border-color: {hex_color(border)}; }}\n"
        f"#window, #clock, #mpris, #custom-audio, #custom-notifications {{ color: {accent_text}; border-color: {hex_color(border)}; }}\n"
        f"#cpu, #memory, #temperature, #disk, #network, #bluetooth, #language, #idle_inhibitor {{ color: {secondary_text}; border-color: {hex_color(border)}; }}\n"
        f"#custom-audio, #custom-launcher, #custom-power-menu, #custom-updates {{ background: {hex_color(surface)}; }}\n"
        f"#idle_inhibitor.activated {{ color: {accent_text}; background: {hex_color(surface)}; border-color: {hex_color(border)}; }}\n"
        f"#temperature.critical, #custom-audio.audio-warning, #custom-audio.audio-error {{ color: {accent_text}; border-color: {hex_color(border)}; }}\n"
        f"#tray {{ border-color: {hex_color(border)}; }}\n"
        f"tooltip {{ border-color: {hex_color(border)}; }}\n"
    )

def load_wallpaper_palette(home: Path | None = None) -> dict[str, object] | None:
    current_home = _home_path(home)
    _config, _style, state_path = _paths(current_home)
    raw = _read_regular(state_path.with_name("wallpaper-palette.json"))
    if raw is None:
        return None
    try:
        palette = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise WaybarSettingsError("Saved wallpaper palette is invalid.") from exc
    if not _wallpaper_palette_css(palette, home=current_home):
        raise WaybarSettingsError("Saved wallpaper palette has invalid color tokens.")
    return palette


def _merge_wallpaper_palette_block(original: bytes, css: str) -> bytes:
    """Replace one managed block while retaining all user CSS around it."""
    begin = b"/* BEGIN ARCH HYPRLAND WALLPAPER PALETTE */"
    end = b"/* END ARCH HYPRLAND WALLPAPER PALETTE */"
    starts = [match.start() for match in re.finditer(re.escape(begin), original)]
    ends = [match.start() for match in re.finditer(re.escape(end), original)]
    if not starts and not ends:
        prefix = original
        if prefix and not prefix.endswith(b"\n"):
            prefix += b"\n"
        if prefix and not prefix.endswith(b"\n\n"):
            prefix += b"\n"
        return prefix + begin + b"\n" + css.encode("utf-8") + end + b"\n"
    if len(starts) != 1 or len(ends) != 1 or ends[0] <= starts[0]:
        raise WaybarSettingsError(
            "The existing wallpaper palette markers are incomplete or ambiguous; the stylesheet was left untouched."
        )
    finish = ends[0] + len(end)
    return original[:starts[0]] + begin + b"\n" + css.encode("utf-8") + end + original[finish:]


def apply_wallpaper_palette(palette: object, home: Path | None = None, reload: bool = True) -> bool:
    """Synchronize Arcana artwork and the active palette in every Waybar stylesheet."""
    current_home = _home_path(home)
    palette_css = _wallpaper_palette_css(palette, home=current_home)
    if not palette_css:
        raise WaybarSettingsError("The supplied wallpaper palette is invalid.")
    css = _arcana_waybar_icon_css(current_home) + palette_css
    _config, style_path, _state = _paths(current_home)
    candidates = (
        style_path,
        style_path.with_name("style-light.css"),
        style_path.with_name("style-dark.css"),
    )
    existing: list[tuple[Path, bytes]] = []
    for candidate in candidates:
        content = _read_regular(candidate)
        if content is not None:
            existing.append((candidate, content))
    # Waybar falls back to style.css when neither appearance-specific file exists.
    if not existing:
        existing.append((style_path, b""))

    writes: dict[Path, tuple[bytes, int]] = {}
    for candidate, original in existing:
        updated = _merge_wallpaper_palette_block(original, css)
        if updated == original:
            continue
        mode = stat.S_IMODE(candidate.stat().st_mode) if candidate.exists() else 0o644
        writes[candidate] = (updated, mode)
    if not writes:
        return False
    # Wallpaper changes happen frequently; keep the transaction rollback-safe
    # without creating a new permanent backup for every rotation tick.
    _publish(writes, current_home, backup_existing=False)
    return request_reload() if reload else False


def _surface_style_css(surface_style: str, theme_mode: str) -> str:
    """Render neutral Waybar design variants; wallpaper remains the only accent source."""
    if theme_mode not in {"light", "dark"}:
        raise WaybarSettingsError("The resolved Waybar palette must be Light or Dark.")
    if surface_style not in SURFACE_STYLES:
        raise WaybarSettingsError("Choose a supported Waybar surface style.")
    if surface_style == "capsule":
        return ""
    module_selectors = (
        "#workspaces, #clock, #mpris, #cpu, #memory, #temperature, #disk, "
        "#network, #bluetooth, #custom-audio, #custom-notifications, #language, "
        "#idle_inhibitor, #custom-launcher, #custom-power-menu, #custom-updates, #tray"
    )
    if surface_style == "minimal":
        return (
            "\n/* Minimal neutral Waybar surfaces. */\n"
            f"{module_selectors} {{ background: transparent; border-color: transparent; "
            "box-shadow: none; }\n"
            "#workspaces button { background: transparent; border-color: transparent; }\n"
            "#custom-launcher { background: transparent; border-color: transparent; }\n"
        )
    if surface_style == "flat":
        surface = "rgba(255, 255, 255, 0.075)" if theme_mode == "dark" else "rgba(0, 0, 0, 0.04)"
        border = "rgba(255, 255, 255, 0.15)" if theme_mode == "dark" else "rgba(0, 0, 0, 0.12)"
        radius = 4
        return (
            "\n/* Flat neutral Waybar surfaces. */\n"
            f"{module_selectors} {{ background: {surface}; border-color: {border}; border-radius: {radius}px; }}\n"
        )
    if surface_style == "translucent":
        # Alpha is applied to the panel itself, not through a window opacity property.
        panel = "rgba(12, 12, 12, 0.48)" if theme_mode == "dark" else "rgba(246, 246, 246, 0.62)"
        panel_border = "rgba(255, 255, 255, 0.18)" if theme_mode == "dark" else "rgba(0, 0, 0, 0.16)"
        surface = "rgba(255, 255, 255, 0.16)" if theme_mode == "dark" else "rgba(255, 255, 255, 0.68)"
        border = "rgba(255, 255, 255, 0.24)" if theme_mode == "dark" else "rgba(0, 0, 0, 0.15)"
        return (
            "\n/* Translucent neutral Waybar panel and module surfaces. */\n"
            "window#waybar { background: transparent; "
            f"background-color: {panel}; border-bottom-color: {panel_border}; }}\n"
            f"{module_selectors} {{ background: {surface}; border-color: {border}; }}\n"
        )
    if surface_style == "islands":
        # Floating islands: transparent bar canvas with independent, softly raised modules.
        surface = "rgba(255, 255, 255, 0.12)" if theme_mode == "dark" else "rgba(255, 255, 255, 0.78)"
        border = "rgba(255, 255, 255, 0.20)" if theme_mode == "dark" else "rgba(0, 0, 0, 0.12)"
        return (
            "\n/* Islands: separated floating modules on a transparent canvas. */\n"
            "window#waybar { background: transparent; background-color: transparent; border: none; }\n"
            f"{module_selectors} {{ background: {surface}; border: 1px solid {border}; "
            "box-shadow: 0 2px 10px rgba(0, 0, 0, 0.18); }\n"
            "#workspaces button { background: transparent; }\n"
        )
    if surface_style == "outline":
        border = "rgba(255, 255, 255, 0.34)" if theme_mode == "dark" else "rgba(0, 0, 0, 0.24)"
        return (
            "\n/* Outline: precise borders with transparent module interiors. */\n"
            f"{module_selectors} {{ background: transparent; border: 1px solid {border}; box-shadow: none; }}\n"
            "#workspaces button { background: transparent; border-color: transparent; }\n"
        )
    if surface_style == "compact":
        surface = "rgba(255, 255, 255, 0.065)" if theme_mode == "dark" else "rgba(0, 0, 0, 0.035)"
        border = "rgba(255, 255, 255, 0.10)" if theme_mode == "dark" else "rgba(0, 0, 0, 0.10)"
        return (
            "\n/* Compact neutral modules; the user's position, size and spacing stay unchanged. */\n"
            f"{module_selectors} {{ background: {surface}; border: 1px solid {border}; box-shadow: none; }}\n"
        )
    raise WaybarSettingsError("Choose a supported Waybar surface style.")

def render_style(
    preferences: dict[str, object],
    theme_mode: str,
    root: Path | None = None,
    nerd_font: str | None = None,
) -> bytes:
    project_root = root or Path(__file__).resolve().parents[2]
    if theme_mode not in {"light", "dark"}:
        raise WaybarSettingsError("The resolved Waybar palette must be Light or Dark.")
    try:
        css = (project_root / "config" / "waybar" / "themes" / f"{theme_mode}.css").read_text(encoding="utf-8")
    except OSError as exc:
        raise WaybarSettingsError("The selected project Waybar theme is unavailable.") from exc
    family = str(preferences["font_family"])
    if not re.fullmatch(r"[A-Za-z0-9 ]+", family):
        raise WaybarSettingsError("The selected font name is unsafe.")
    family_css = f'"{family}", sans-serif'
    css, count = re.subn(
        r"(?m)^(\s*font-family:\s*)[^;]+;",
        lambda match: f"{match.group(1)}{family_css};",
        css,
        count=1,
    )
    if count != 1:
        raise WaybarSettingsError("The project Waybar stylesheet has no supported font-family rule.")
    css, count = re.subn(
        r"(?m)^(\s*font-size:\s*)\d+px;",
        lambda match: f"{match.group(1)}{int(preferences['font_size'])}px;",
        css,
        count=1,
    )
    if count != 1:
        raise WaybarSettingsError("The project Waybar stylesheet has no supported font-size rule.")
    css += _surface_style_css(str(preferences["surface_style"]), theme_mode)
    module_padding = preferences["module_padding"]
    corner_radius = preferences["corner_radius"]
    for name, number in (("module padding", module_padding), ("corner radius", corner_radius)):
        if isinstance(number, bool) or not isinstance(number, int) or not 0 <= number <= 24:
            raise WaybarSettingsError(f"{name.title()} must be between 0 and 24.")
    css += (
        "\n/* Bounded Waybar Studio spacing and shape controls. */\n"
        f"#workspaces button, #window, #clock, #mpris, #cpu, #memory, #temperature, #disk, "
        f"#network, #bluetooth, #custom-audio, #custom-notifications, #language, "
        f"#idle_inhibitor, #custom-launcher, #tray {{ "
        f"padding-left: {module_padding}px; padding-right: {module_padding}px; "
        f"border-radius: {corner_radius}px; }}\n"
        f"#workspaces button, #window, #clock, #mpris, #cpu, #memory, #temperature, #disk, "
        f"#network, #bluetooth, #custom-audio, #custom-notifications, #language, "
        f"#idle_inhibitor, #custom-launcher, #tray {{ margin: 3px 1px; }}\n"
        f"tooltip {{ border-radius: {corner_radius}px; }}\n"
    )
    # Arcana artwork and wallpaper-derived colors are one managed layer in
    # every appearance-specific stylesheet. Wallpaper updates can replace this
    # block without touching the user's surrounding CSS.
    managed_css = _arcana_waybar_icon_css()
    palette = load_wallpaper_palette()
    if palette is not None:
        managed_css += _wallpaper_palette_css(palette, theme_mode)
    css += (
        "\\n/* BEGIN ARCH HYPRLAND WALLPAPER PALETTE */\\n"
        + managed_css
        + "/* END ARCH HYPRLAND WALLPAPER PALETTE */\\n"
    )
    if preferences["icon_style"] == "nerd":
        if not nerd_font:
            raise WaybarSettingsError("Nerd Font icons are unavailable.")
        css += (
            "\n/* Optional Nerd Font glyphs for CPU and memory modules. */\n"
            f'#cpu, #memory {{ font-family: "{nerd_font}", "{family}", sans-serif; }}\n'
        )
    css += (
        "\n/* Large, readable clock; other modules retain icon-only formats. */\n"
        "#clock { font-size: 24px; font-weight: 800; letter-spacing: 0.3px; "
        "padding-left: 14px; padding-right: 14px; }\n"
    )
    return css.encode("utf-8")


def _update_config(config: dict[str, object], preferences: dict[str, object]) -> dict[str, object]:
    result = dict(config)
    # Merge new shipped modules into older user configs without replacing user customizations.
    defaults_path = Path(__file__).resolve().parents[2] / "config" / "waybar" / "config.jsonc"
    try:
        defaults = json.loads(defaults_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WaybarSettingsError("The project Waybar module catalogue is unavailable.") from exc
    structural = {"layer", "position", "height", "width", "spacing", "fixed-center",
                  "reload_style_on_change", "modules-left", "modules-center", "modules-right"}
    for key, value in defaults.items():
        if key not in structural:
            result.setdefault(key, value)
    sections = ("modules-left", "modules-center", "modules-right")
    original_sections: dict[str, list[str]] = {}
    for section in sections:
        values = result.get(section)
        if not isinstance(values, list) or any(not isinstance(item, str) for item in values):
            raise WaybarSettingsError(f"The existing Waybar {section} list is invalid.")
        if len(values) != len(set(values)):
            raise WaybarSettingsError(f"The existing Waybar {section} contains duplicate modules.")
        original_sections[section] = list(values)
    all_modules = [module for section in sections for module in original_sections[section]]
    for key in MODULE_KEYS:
        module = MODULE_IDS[key]
        count = all_modules.count(module)
        if key in {"workspaces", "clock", "audio"} and count != 1:
            raise WaybarSettingsError(
                f"The existing Waybar config must retain exactly one {module} module; it was left unchanged."
            )
        if key in OPTIONAL_MODULES and count > 1:
            raise WaybarSettingsError(
                f"The existing Waybar config contains duplicate {module} modules; it was left unchanged."
            )
    positions = preferences.get("module_positions")
    if not isinstance(positions, dict) or set(positions) != set(MODULE_KEYS):
        raise WaybarSettingsError("Module placement must define each supported module exactly once.")
    for key in MODULE_KEYS:
        allowed = (*MODULE_ZONES, "hidden") if key in OPTIONAL_MODULES else MODULE_ZONES
        if positions[key] not in allowed:
            raise WaybarSettingsError(f"Choose a valid location for the {key} module.")
    managed_ids = set(MODULE_IDS.values())
    sequence = preferences.get("module_sequence")
    order = preferences.get("module_order", "project")
    if (
        not isinstance(sequence, list)
        or len(sequence) != len(MODULE_KEYS)
        or any(not isinstance(key, str) for key in sequence)
        or set(sequence) != set(MODULE_KEYS)
    ):
        raise WaybarSettingsError("Custom module order must contain every supported module exactly once.")
    if order not in (*MODULE_ORDER_PRESETS, "custom"):
        raise WaybarSettingsError("Choose a supported module order preset.")
    # Keep project-supported modules in the requested zones. Unmanaged modules
    # retain their original zone and relative order, and follow managed entries.
    for section, zone in zip(sections, MODULE_ZONES):
        unmanaged = [
            item for item in original_sections[section]
            if item not in managed_ids and item != "custom/power-menu"
        ]
        managed = [
            MODULE_IDS[key] for key in sequence
            if positions[key] == zone
        ]
        result[section] = managed + unmanaged
    # Keep the fixed Power Menu control beside the app launcher regardless
    # of the user's configurable module order and placement preferences.
    left = result["modules-left"]
    launcher_index = left.index("custom/launcher") if "custom/launcher" in left else -1
    left.insert(launcher_index + 1, "custom/power-menu")
    clock_format = {
        "compact_24": "%H:%M",
        "standard_24": "%a %d %b  %H:%M",
        "standard_12": "%a %d %b  %I:%M %p",
        "long_24": "%A, %d %B %Y  %H:%M",
    }[str(preferences["clock_format"])]
    clock = result.get("clock", {})
    if not isinstance(clock, dict):
        raise WaybarSettingsError("The existing Waybar clock module configuration is invalid.")
    clock = dict(clock)
    clock["format"] = "{:" + clock_format + "}"
    clock.setdefault("tooltip-format", "{:%A, %d %B %Y  %H:%M:%S}")
    result["clock"] = clock
    for name in ("cpu", "memory"):
        module = result.get(name, {})
        if not isinstance(module, dict):
            raise WaybarSettingsError(f"The existing Waybar {name} module configuration is invalid.")
        module = dict(module)
        if preferences["icon_style"] == "nerd":
            module["format"] = "" if name == "cpu" else ""
        else:
            module["format"] = "◉" if name == "cpu" else "▤"
        result[name] = module
    tray = result.get("tray", {})
    if not isinstance(tray, dict):
        raise WaybarSettingsError("The existing Waybar tray module configuration is invalid.")
    if positions["tray"] != "hidden" and not tray:
        tray = {"spacing": 8}
    tray = dict(tray)
    tray_size = tray.get("icon-size", 40)
    tray["icon-size"] = max(40, tray_size) if isinstance(tray_size, int) and not isinstance(tray_size, bool) else 40
    result["tray"] = tray
    tray = result.get("tray")
    if not isinstance(tray, dict):
        raise WaybarSettingsError("The existing Waybar tray configuration is invalid.")
    tray = dict(tray)
    tray_size = tray.get("icon-size", 48)
    tray["icon-size"] = max(48, tray_size) if isinstance(tray_size, int) and not isinstance(tray_size, bool) else 48
    result["tray"] = tray
    position = str(preferences["position"])
    result["position"] = position
    result["spacing"] = int(preferences["spacing"])
    result["on-sigusr2"] = "reload"
    if position in {"top", "bottom"}:
        result["height"] = max(56, int(preferences["thickness"]))
        result.pop("width", None)
    else:
        result["width"] = max(56, int(preferences["thickness"]))
        result.pop("height", None)
    return result


def _backup_name(path: Path) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    candidate = path.with_name(f"{path.name}.backup.{stamp}")
    index = 0
    while candidate.exists() or candidate.is_symlink():
        index += 1
        candidate = path.with_name(f"{path.name}.backup.{stamp}.{index}")
    return candidate


def _atomic_write(path: Path, data: bytes, mode: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700 if path.name == "waybar.json" else 0o755)
    if path.is_symlink():
        raise WaybarSettingsError(f"Refusing to replace a symlink: {path.name}.")
    if path.exists() and not path.is_file():
        raise WaybarSettingsError(f"Refusing to replace a non-file: {path.name}.")
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
        directory_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def _publish(
    files: dict[Path, tuple[bytes, int]],
    home: Path,
    *,
    backup_existing: bool = True,
) -> tuple[Path, ...]:
    snapshots: dict[Path, tuple[bytes | None, int]] = {}
    backups: list[Path] = []
    staged: dict[Path, Path] = {}
    for path in files:
        _safe_path(path, home)
        original = _read_regular(path)
        mode = 0o644
        if original is not None:
            mode = stat.S_IMODE(path.stat().st_mode)
            if backup_existing:
                backup = _backup_name(path)
                shutil.copy2(path, backup)
                backups.append(backup)
        snapshots[path] = (original, mode)
    try:
        for path, (data, mode) in files.items():
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700 if path.name == "waybar.json" else 0o755)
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
                directory_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
        except Exception:
            for path in reversed(published):
                original, mode = snapshots[path]
                if original is None:
                    try:
                        path.unlink()
                    except FileNotFoundError:
                        pass
                else:
                    _atomic_write(path, original, mode)
            raise
    finally:
        for temporary in staged.values():
            try:
                temporary.unlink()
            except FileNotFoundError:
                pass
    return tuple(backups)


def request_reload() -> bool:
    """Ask already-running Waybar processes to reload; never start/restart one."""
    executable = shutil.which("pgrep", path="/usr/bin:/bin")
    if not executable:
        return False
    try:
        result = subprocess.run(
            [executable, "-x", "waybar"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=3,
            check=False,
            shell=False,
            env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    if result.returncode != 0:
        return False
    signaled = False
    for item in result.stdout.splitlines():
        if item.strip().isdigit():
            try:
                os.kill(int(item.strip()), signal.SIGUSR2)
                signaled = True
            except (ProcessLookupError, PermissionError):
                continue
    return signaled


def apply_surface_style(
    value: object,
    root: Path | None = None,
    home: Path | None = None,
    fonts: Iterable[str] | None = None,
    nerd_font: str | None = None,
    reload: bool = True,
) -> dict[str, object]:
    """Change only Waybar stylesheets/preferences; never rewrite its module config."""
    if os.geteuid() == 0:
        raise WaybarSettingsError("Run Waybar Studio as the normal desktop user, never as root.")
    current_home = _home_path(home)
    preferences = normalize_preferences(value, fonts, nerd_font)
    project_root = root or Path(__file__).resolve().parents[2]
    _config_path, style_path, state_path = _paths(current_home)
    style_theme = _resolved_theme(str(preferences["theme"]))
    style_bytes = render_style(preferences, style_theme, project_root, nerd_font)
    if preferences["theme"] == "system":
        light_style_bytes = render_style(preferences, "light", project_root, nerd_font)
        dark_style_bytes = render_style(preferences, "dark", project_root, nerd_font)
    else:
        light_style_bytes = style_bytes
        dark_style_bytes = style_bytes
    state = {"schema": 9, **preferences}
    state_bytes = (json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    backups = _publish(
        {
            style_path: (style_bytes, 0o644),
            style_path.with_name("style-light.css"): (light_style_bytes, 0o644),
            style_path.with_name("style-dark.css"): (dark_style_bytes, 0o644),
            state_path: (state_bytes, 0o600),
        },
        current_home,
    )
    reloaded = request_reload() if reload else False
    return {
        "theme": style_theme,
        "surface_style": preferences["surface_style"],
        "backups": tuple(str(path) for path in backups),
        "reloaded": reloaded,
        "config_unchanged": True,
    }


def apply_settings(
    value: object,
    root: Path | None = None,
    home: Path | None = None,
    fonts: Iterable[str] | None = None,
    nerd_font: str | None = None,
    reload: bool = True,
) -> dict[str, object]:
    if os.geteuid() == 0:
        raise WaybarSettingsError("Run Waybar Studio as the normal desktop user, never as root.")
    current_home = _home_path(home)
    preferences = normalize_preferences(value, fonts, nerd_font)
    project_root = root or Path(__file__).resolve().parents[2]
    config_path, style_path, state_path = _paths(current_home)
    config_source = project_root / "config" / "waybar" / "config.jsonc"
    style_theme = _resolved_theme(str(preferences["theme"]))
    try:
        current_config = _read_regular(config_path)
        config_data = current_config if current_config is not None else config_source.read_bytes()
        config = json.loads(config_data.decode("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WaybarSettingsError(
            "The existing Waybar config is not valid plain JSON. It was left untouched; JSONC comments and custom syntax are not rewritten."
        ) from exc
    if not isinstance(config, dict):
        raise WaybarSettingsError("The existing Waybar config must be a JSON object.")
    try:
        rendered_config = _update_config(config, preferences)
        config_bytes = (json.dumps(rendered_config, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        style_bytes = render_style(preferences, style_theme, project_root, nerd_font)
        if preferences["theme"] == "system":
            light_style_bytes = render_style(preferences, "light", project_root, nerd_font)
            dark_style_bytes = render_style(preferences, "dark", project_root, nerd_font)
        else:
            # An explicit Waybar-only theme is applied consistently regardless
            # of the desktop's global light/dark preference.
            light_style_bytes = style_bytes
            dark_style_bytes = style_bytes
    except (TypeError, ValueError) as exc:
        raise WaybarSettingsError("Waybar settings could not be rendered safely.") from exc
    style_light_path = style_path.with_name("style-light.css")
    style_dark_path = style_path.with_name("style-dark.css")
    state = {"schema": 9, **preferences}
    state_bytes = (json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    backups = _publish(
        {
            config_path: (config_bytes, 0o644),
            style_path: (style_bytes, 0o644),
            style_light_path: (light_style_bytes, 0o644),
            style_dark_path: (dark_style_bytes, 0o644),
            state_path: (state_bytes, 0o600),
        },
        current_home,
    )
    reloaded = request_reload() if reload else False
    return {
        "theme": style_theme,
        "position": preferences["position"],
        "backups": tuple(str(path) for path in backups),
        "reloaded": reloaded,
    }
