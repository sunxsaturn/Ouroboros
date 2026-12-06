#!/usr/bin/env python3
"""Persist and apply the user's System / Light / Dark appearance preference."""
from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import base64
import configparser
import colorsys
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Callable, Sequence

SCHEMA = "org.gnome.desktop.interface"
GTK_THEME = "Ouroboros-Obsidian"
COLOR_KEY = "color-scheme"
MODE_TO_GSETTINGS = {
    "system": "default",
    "light": "prefer-light",
    "dark": "prefer-dark",
}
RUNNER = Callable[..., subprocess.CompletedProcess[str]]
MAX_USER_CONFIG_BYTES = 1024 * 1024


class AppearanceError(RuntimeError):
    """A desktop appearance setting could not be safely applied."""


def _home() -> Path:
    try:
        return Path.home().resolve(strict=True)
    except OSError as exc:
        raise AppearanceError("The current user's home directory is unavailable.") from exc


def _safe_user_path(path: Path) -> Path:
    """Reject symlinks and paths outside the home before resolving anything."""
    home = _home()
    candidate = Path(os.path.abspath(os.fspath(path)))
    if candidate == home or home not in candidate.parents:
        raise AppearanceError("Refusing an appearance path outside the user's home directory.")

    current = home
    try:
        for component in candidate.relative_to(home).parts:
            current = current / component
            if current.is_symlink():
                raise AppearanceError("Refusing a symlink in the user appearance path.")
    except ValueError as exc:
        raise AppearanceError("Refusing an appearance path outside the user's home directory.") from exc

    resolved = candidate.resolve(strict=False)
    if resolved == home or home not in resolved.parents:
        raise AppearanceError("Refusing an appearance path outside the user's home directory.")
    return candidate


def _config_home() -> Path:
    configured = os.environ.get("XDG_CONFIG_HOME")
    path = Path(configured) if configured else _home() / ".config"
    if not path.is_absolute():
        raise AppearanceError("XDG_CONFIG_HOME must be an absolute path.")
    return _safe_user_path(path)


def _state_file() -> Path:
    configured = os.environ.get("XDG_STATE_HOME")
    path = Path(configured) if configured else _home() / ".local" / "state"
    if not path.is_absolute():
        raise AppearanceError("XDG_STATE_HOME must be an absolute path.")
    return _safe_user_path(path) / "arch-hyprland-desktop" / "appearance.json"


def _run(argv: Sequence[str], runner: RUNNER = subprocess.run) -> str:
    try:
        result = runner(
            list(argv),
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AppearanceError(f"Could not run {argv[0]}: {exc}") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "command failed").strip()
        raise AppearanceError(detail[:400])
    return result.stdout.strip()


def _schema_keys(runner: RUNNER = subprocess.run) -> set[str]:
    output = _run(["gsettings", "list-keys", SCHEMA], runner)
    return {line.strip() for line in output.splitlines() if line.strip()}


def _gsettings_get(key: str, runner: RUNNER = subprocess.run) -> str:
    return _run(["gsettings", "get", SCHEMA, key], runner)


def _gsettings_set(key: str, value: str, runner: RUNNER = subprocess.run) -> None:
    _run(["gsettings", "set", SCHEMA, key, value], runner)


def _unquote_gvariant(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == "'" and value[-1] == "'":
        return value[1:-1].replace("\\'", "'")
    return value


def _user_files() -> dict[str, Path]:
    config = _config_home()
    return {
        "gtk3": config / "gtk-3.0" / "settings.ini",
        "gtk4": config / "gtk-4.0" / "settings.ini",
        "gtk3_css": config / "gtk-3.0" / "gtk.css",
        "gtk4_css": config / "gtk-4.0" / "gtk.css",
        "qt5": config / "qt5ct" / "qt5ct.conf",
        "qt6": config / "qt6ct" / "qt6ct.conf",
        "fuzzel": config / "fuzzel" / "fuzzel.ini",
        "waybar": config / "waybar" / "style.css",
        "swaync": config / "swaync" / "style.css",
        "hyprland_palette": config / "hypr" / "arch-hyprland-desktop" / "palette.lua",
        "kitty_config": config / "kitty" / "kitty.conf",
        "kitty_accent": config / "kitty" / "arch-hyprland-accent.conf",
    }


def _capture_user_file(path: Path) -> dict[str, object]:
    path = _safe_user_path(path)
    if path.is_symlink():
        raise AppearanceError(f"Refusing a symlinked user appearance file: {path.name}")
    if not path.exists():
        return {"exists": False, "content": "", "mode": 0o600, "last_written_sha256": ""}
    if not path.is_file():
        raise AppearanceError(f"Refusing a non-regular user appearance file: {path.name}")
    try:
        info = path.stat()
        if info.st_size > MAX_USER_CONFIG_BYTES:
            raise AppearanceError(f"Refusing an oversized user appearance file: {path.name}")
        data = path.read_bytes()
    except OSError as exc:
        raise AppearanceError(f"Could not preserve the existing user file: {path.name}") from exc
    return {
        "exists": True,
        "content": base64.b64encode(data).decode("ascii"),
        "mode": info.st_mode & 0o777,
        "last_written_sha256": "",
    }


def _load_state() -> dict[str, object] | None:
    path = _state_file()
    if path.is_symlink():
        raise AppearanceError("Refusing a symlinked appearance state file.")
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AppearanceError("The saved appearance state is unreadable; no settings were changed.") from exc
    if not isinstance(data, dict) or data.get("schema") not in {1, 2}:
        raise AppearanceError("The saved appearance state has an unsupported format.")
    if not isinstance(data.get("original"), dict):
        raise AppearanceError("The saved appearance baseline is invalid.")
    if data.get("schema") == 1:
        data["files"] = {}
    if not isinstance(data.get("files", {}), dict):
        raise AppearanceError("The saved appearance file baseline is invalid.")
    return data


def _atomic_write(path: Path, content: bytes, mode: int = 0o600) -> None:
    path = _safe_user_path(path)
    if path.is_symlink():
        raise AppearanceError(f"Refusing to replace a symlink: {path}")
    if len(content) > MAX_USER_CONFIG_BYTES:
        raise AppearanceError("Refusing to write an oversized appearance configuration.")
    if path.exists() and path.is_file() and path.read_bytes() == content:
        return
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode & 0o777)
        os.replace(temporary, path)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def _capture_baseline(keys: set[str], runner: RUNNER) -> dict[str, object]:
    baseline: dict[str, object] = {}
    for key in (COLOR_KEY, "gtk-theme"):
        if key in keys:
            baseline[key] = _gsettings_get(key, runner)
    if COLOR_KEY not in baseline:
        raise AppearanceError("The desktop settings schema does not expose color-scheme.")
    files = {name: _capture_user_file(path) for name, path in _user_files().items()}
    return {"gsettings": baseline, "files": files}


def _ensure_state(keys: set[str], runner: RUNNER) -> dict[str, object]:
    state = _load_state()
    if state is not None:
        return state
    baseline = _capture_baseline(keys, runner)
    state = {
        "schema": 2,
        "mode": "system",
        "original": baseline["gsettings"],
        "files": baseline["files"],
    }
    path = _state_file()
    _atomic_write(path, (json.dumps(state, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    return state


def _apply_gsettings(mode: str, keys: set[str], state: dict[str, object], runner: RUNNER) -> str:
    baseline = state["original"]
    assert isinstance(baseline, dict)
    if mode == "system":
        desired = {key: str(value) for key, value in baseline.items()}
        desired.setdefault(COLOR_KEY, "'default'")
        resolved = _unquote_gvariant(desired[COLOR_KEY])
        if resolved == "prefer-dark":
            palette_mode = "dark"
        elif resolved == "prefer-light":
            palette_mode = "light"
        else:
            original_theme = _unquote_gvariant(desired.get("gtk-theme", ""))
            palette_mode = "dark" if "dark" in original_theme.lower() else "light"
    else:
        desired = {COLOR_KEY: f"'{MODE_TO_GSETTINGS[mode]}'"}
        palette_mode = mode
    if "gtk-theme" in keys:
        desired["gtk-theme"] = f"'{GTK_THEME}'"

    old_values: dict[str, str] = {}
    for key in desired:
        if key in keys:
            old_values[key] = _gsettings_get(key, runner)
    changed: list[str] = []
    try:
        for key, value in desired.items():
            if key in keys:
                _gsettings_set(key, value, runner)
                changed.append(key)
    except AppearanceError:
        for key in reversed(changed):
            try:
                _gsettings_set(key, old_values[key], runner)
            except AppearanceError:
                pass
        raise
    return palette_mode


def _file_record(state: dict[str, object], name: str) -> dict[str, object]:
    files = state.setdefault("files", {})
    assert isinstance(files, dict)
    record = files.get(name)
    if not isinstance(record, dict):
        record = {"exists": False, "content": "", "mode": 0o600, "last_written_sha256": ""}
        files[name] = record
    return record


def _restore_user_file(path: Path, state: dict[str, object], name: str) -> None:
    path = _safe_user_path(path)
    record = _file_record(state, name)
    last_hash = str(record.get("last_written_sha256", ""))
    if not last_hash:
        return
    if path.is_symlink():
        raise AppearanceError(f"Refusing to restore a symlinked user file: {path.name}")
    if not path.exists():
        raise AppearanceError(f"The managed appearance file disappeared: {path.name}")
    try:
        current = path.read_bytes()
    except OSError as exc:
        raise AppearanceError(f"Could not inspect the managed appearance file: {path.name}") from exc
    if hashlib.sha256(current).hexdigest() != last_hash:
        raise AppearanceError(
            f"{path.name} changed outside Customization. It was left untouched; review it before restoring System mode."
        )
    if record.get("exists"):
        try:
            original = base64.b64decode(str(record.get("content", "")), validate=True)
        except ValueError as exc:
            raise AppearanceError(f"The saved original {path.name} is invalid.") from exc
        _atomic_write(path, original, int(record.get("mode", 0o600)))
    else:
        path.unlink()
    record["last_written_sha256"] = ""


def _restore_captured_file(path: Path, snapshot: dict[str, object]) -> None:
    """Restore a current-operation snapshot during an incomplete appearance change."""
    path = _safe_user_path(path)
    if path.is_symlink():
        raise AppearanceError(f"Refusing to restore a symlinked user file: {path.name}")
    if snapshot.get("exists"):
        try:
            data = base64.b64decode(str(snapshot.get("content", "")), validate=True)
        except ValueError as exc:
            raise AppearanceError(f"The saved rollback data for {path.name} is invalid.") from exc
        _atomic_write(path, data, int(snapshot.get("mode", 0o600)))
    elif path.exists():
        if not path.is_file():
            raise AppearanceError(f"Refusing to remove a non-regular rollback target: {path.name}")
        path.unlink()


def _ensure_managed_file_unchanged(path: Path, record: dict[str, object]) -> None:
    expected = str(record.get("last_written_sha256", ""))
    if not expected:
        return
    if path.is_symlink():
        raise AppearanceError(f"Refusing a symlinked managed appearance file: {path.name}")
    if not path.exists() or not path.is_file():
        raise AppearanceError(f"The managed appearance file disappeared: {path.name}")
    try:
        current = path.read_bytes()
    except OSError as exc:
        raise AppearanceError(f"Could not inspect the managed appearance file: {path.name}") from exc
    if hashlib.sha256(current).hexdigest() != expected:
        raise AppearanceError(
            f"{path.name} changed outside Customization. It was left untouched; review it before changing themes."
        )


def _hex_rgb(value: object) -> tuple[int, int, int]:
    if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise AppearanceError("Wallpaper palette contains an invalid RGB color.")
    return tuple(int(value[index:index + 2], 16) for index in (1, 3, 5))


def _hex(value: tuple[int, int, int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*value)


def _luminance(rgb: tuple[int, int, int]) -> float:
    channels = []
    for channel in rgb:
        value = channel / 255
        channels.append(value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def _contrast(first: tuple[int, int, int], second: tuple[int, int, int]) -> float:
    high, low = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def _blend(first: tuple[int, int, int], second: tuple[int, int, int], amount: float) -> tuple[int, int, int]:
    return tuple(round(left * (1 - amount) + right * amount) for left, right in zip(first, second))


def _eligible_accent(value: object) -> tuple[int, int, int] | None:
    try:
        rgb = _hex_rgb(value)
    except AppearanceError:
        return None
    hue, saturation, brightness = colorsys.rgb_to_hsv(*(channel / 255 for channel in rgb))
    degrees = hue * 360
    # Red, green, blue and purple are eligible. Yellow, orange and brown
    # hues (15°–75°) are excluded from every generated desktop accent.
    if 15 <= degrees < 75 or saturation < 0.24 or brightness < 0.22 or brightness > 0.96:
        return None
    return rgb


def _wallpaper_palette_for_mode(value: object, mode: str) -> dict[str, object]:
    if mode not in {"light", "dark"}:
        raise AppearanceError("Wallpaper accents require a resolved Light or Dark palette.")
    if not isinstance(value, dict) or value.get("schema") != 1:
        raise AppearanceError("Saved wallpaper palette uses an unsupported format.")
    source = value.get("source", "")
    if not isinstance(source, str) or len(source) > 4096:
        raise AppearanceError("Wallpaper palette source metadata is invalid.")
    fallback_used = bool(value.get("fallback_used", False))
    accent = _eligible_accent(value.get("accent"))
    secondary = _eligible_accent(value.get("secondary"))

    def neutral(value: object) -> tuple[int, int, int] | None:
        try:
            rgb = _hex_rgb(value)
        except AppearanceError:
            return None
        if max(rgb) - min(rgb) <= 5 and 0.22 <= rgb[0] / 255 <= 0.96:
            return rgb
        return None

    # Preserve the engine's image-derived grayscale fallback exactly. It is
    # deliberately neutral, marked as fallback, and must not become a theme hue.
    if fallback_used:
        neutral_accent = neutral(value.get("accent"))
        neutral_secondary = neutral(value.get("secondary"))
        if neutral_accent is not None and neutral_secondary is not None:
            accent = neutral_accent
            secondary = neutral_secondary

    # If only one eligible image color exists, that image color fills both roles.
    # Invalid/prohibited colors never fall back to a predefined theme hue.
    if accent is None and secondary is not None:
        accent = secondary
        fallback_used = True
    if secondary is None and accent is not None:
        secondary = accent
        fallback_used = True
    if accent is None and secondary is None:
        source_colors = []
        for field in ("accent", "secondary"):
            try:
                source_colors.append(_hex_rgb(value.get(field)))
            except AppearanceError:
                pass
        mean_luminance = (
            sum(_luminance(color) for color in source_colors) / len(source_colors)
            if source_colors else 0.5
        )
        if mode == "dark":
            shade = round(120 + 64 * mean_luminance)
            secondary_shade = min(196, shade + 8)
        else:
            shade = round(72 + 56 * mean_luminance)
            secondary_shade = max(56, shade - 8)
        accent = (shade, shade, shade)
        secondary = (secondary_shade, secondary_shade, secondary_shade)
        fallback_used = True

    background = (12, 12, 12) if mode == "dark" else (246, 246, 246)
    foreground = (242, 242, 242) if mode == "dark" else (18, 18, 18)
    surface = _blend(background, accent, 0.14)
    border = _blend(background, accent, 0.56)
    white = (255, 255, 255)
    near_black = (8, 8, 8)
    accent_foreground = white if _contrast(accent, white) >= _contrast(accent, near_black) else near_black
    focus = accent if _contrast(accent, background) >= 3.0 else _blend(accent, foreground, 0.34)
    return {
        "schema": 1,
        "source": source,
        "mode": mode,
        "accent": _hex(accent),
        "secondary": _hex(secondary),
        "surface_tint": _hex(surface),
        "border": _hex(border),
        "focus": _hex(focus),
        "foreground": _hex(foreground),
        "accent_foreground": _hex(accent_foreground),
        "fallback_used": fallback_used,
    }

def _wallpaper_palette_path() -> Path:
    return _safe_user_path(_config_home() / "arch-hyprland-desktop" / "wallpaper-palette.json")


def _load_wallpaper_palette(mode: str) -> dict[str, object] | None:
    path = _wallpaper_palette_path()
    if path.is_symlink():
        raise AppearanceError("Refusing a symlinked wallpaper palette file.")
    if not path.exists():
        return None
    if not path.is_file() or path.stat().st_size > 64 * 1024:
        raise AppearanceError("Wallpaper palette is not a small regular file.")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise AppearanceError("Saved wallpaper palette is unreadable.") from exc
    return _wallpaper_palette_for_mode(value, mode)


def _managed_css(path: Path, name: str, css: str, state: dict[str, object]) -> bool:
    record = _file_record(state, name)
    _ensure_managed_file_unchanged(path, record)
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise AppearanceError(f"Refusing an unsafe managed CSS file: {path.name}")
    original = path.read_bytes() if path.exists() else b""
    existing = original
    begin = f"/* BEGIN ARCH HYPRLAND {name.upper()} WALLPAPER ACCENTS */".encode("ascii")
    end = f"/* END ARCH HYPRLAND {name.upper()} WALLPAPER ACCENTS */".encode("ascii")
    has_begin, has_end = begin in original, end in original
    if has_begin != has_end:
        raise AppearanceError(f"The managed accent block in {path.name} is incomplete.")
    if has_begin:
        start = original.index(begin)
        finish = original.index(end, start) + len(end)
        original = original[:start] + original[finish:]
    block = begin + b"\n" + css.encode("utf-8") + b"\n" + end + b"\n"
    updated = original.rstrip() + b"\n\n" + block
    if updated == existing:
        record["last_written_sha256"] = hashlib.sha256(updated).hexdigest()
        return False
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o600
    _atomic_write(path, updated, mode or 0o600)
    record["last_written_sha256"] = hashlib.sha256(updated).hexdigest()
    return True


def _managed_text_block(path: Path, name: str, content: str, state: dict[str, object]) -> None:
    """Replace only a marked block in a user-owned text configuration."""
    record = _file_record(state, name)
    _ensure_managed_file_unchanged(path, record)
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise AppearanceError(f"Refusing an unsafe managed text file: {path.name}")
    original = path.read_bytes() if path.exists() else b""
    begin = f"# BEGIN ARCH HYPRLAND {name.upper()} WALLPAPER ACCENTS".encode("ascii")
    end = f"# END ARCH HYPRLAND {name.upper()} WALLPAPER ACCENTS".encode("ascii")
    has_begin, has_end = begin in original, end in original
    if has_begin != has_end:
        raise AppearanceError(f"The managed accent block in {path.name} is incomplete.")
    if has_begin:
        start = original.index(begin)
        finish = original.index(end, start) + len(end)
        original = original[:start] + original[finish:]
    block = begin + b"\n" + content.encode("utf-8") + b"\n" + end + b"\n"
    updated = original.rstrip() + b"\n\n" + block
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o600
    _atomic_write(path, updated, mode or 0o600)
    record["last_written_sha256"] = hashlib.sha256(updated).hexdigest()


def _write_kitty_accent(palette: dict[str, object], state: dict[str, object]) -> None:
    """Publish only Kitty accent roles and preserve its base theme and user options."""
    files = _user_files()
    palette = _wallpaper_palette_for_mode(palette, str(palette.get("mode", "dark")))
    accent = str(palette["accent"])
    secondary = str(palette["secondary"])
    foreground = str(palette["foreground"])
    accent_foreground = str(palette["accent_foreground"])
    surface = str(palette["surface_tint"])
    data = (
        "# Generated from the active wallpaper; base colors remain user-owned.\n"
        f"cursor {accent}\n"
        f"cursor_text_color {accent_foreground}\n"
        f"selection_background {surface}\n"
        f"selection_foreground {foreground}\n"
        f"url_color {secondary}\n"
        f"color4 {accent}\n"
        f"color5 {secondary}\n"
        f"color12 {accent}\n"
        f"color13 {secondary}\n"
        f"active_tab_background {accent}\n"
        f"active_tab_foreground {accent_foreground}\n"
    ).encode("utf-8")
    accent_path = files["kitty_accent"]
    record = _file_record(state, "kitty_accent")
    _ensure_managed_file_unchanged(accent_path, record)
    _atomic_write(accent_path, data, 0o600)
    record["last_written_sha256"] = hashlib.sha256(data).hexdigest()
    _managed_text_block(
        files["kitty_config"],
        "kitty_config",
        "include ./arch-hyprland-accent.conf",
        state,
    )


def _gtk_accent_css(palette: dict[str, object]) -> str:
    palette = _wallpaper_palette_for_mode(palette, str(palette.get("mode", "dark")))
    accent = str(palette["accent"])
    secondary = str(palette["secondary"])
    surface = str(palette["surface_tint"])
    border = str(palette["border"])
    focus = str(palette["focus"])
    foreground = str(palette["foreground"])
    accent_foreground = str(palette["accent_foreground"])
    return (
        f"@define-color accent_bg_color {accent};\n"
        f"@define-color accent_fg_color {accent_foreground};\n"
        f"@define-color accent_color {accent};\n"
        f"@define-color theme_selected_bg_color {surface};\n"
        f"@define-color theme_selected_fg_color {foreground};\n"
        f"selection {{ background-color: {accent}; color: {accent_foreground}; }}\n"
        f"button.suggested-action {{ background-color: {accent}; color: {accent_foreground}; border-color: {border}; }}\n"
        f"button:hover, button:focus, entry:focus {{ border-color: {focus}; outline-color: {focus}; }}\n"
        f"progressbar progress {{ background-color: {secondary}; }}\n"
    )


def _write_gtk_accent_css(palette: dict[str, object], state: dict[str, object]) -> bool:
    files = _user_files()
    css = _gtk_accent_css(palette)
    changed3 = _managed_css(files["gtk3_css"], "gtk3_css", css, state)
    changed4 = _managed_css(files["gtk4_css"], "gtk4_css", css, state)
    return changed3 or changed4


def _fuzzel_color(value: object) -> str:
    rgb = _hex_rgb(value)
    return "".join(f"{channel:02x}" for channel in rgb) + "ff"


def _write_swaync_css(palette: dict[str, object], state: dict[str, object]) -> bool:
    # Wallpaper changes must preserve the user's SwayNC Studio layout/typography.
    from settings import notifications as notification_settings
    preferences = notification_settings.load_preferences()
    css = notification_settings.render_css(preferences, palette)
    return _managed_css(_user_files()["swaync"], "swaync", css, state)


def _write_hyprland_palette(palette: dict[str, object], state: dict[str, object]) -> None:
    path = _user_files()["hyprland_palette"]
    record = _file_record(state, "hyprland_palette")
    _ensure_managed_file_unchanged(path, record)
    accent = "".join(f"{channel:02x}" for channel in _hex_rgb(palette["accent"]))
    secondary = "".join(f"{channel:02x}" for channel in _hex_rgb(palette["secondary"]))
    inactive = "".join(f"{channel:02x}" for channel in _hex_rgb(palette["border"]))
    lua = (
        "-- Generated by Arch Hyprland Wallpaper. Do not edit this file manually.\n"
        "hl.config({\n"
        "    general = {\n"
        "        col = {\n"
        f'            active_border = {{ colors = {{"rgba({accent}ff)", "rgba({secondary}ff)"}}, angle = 45 }},\n'
        f'            inactive_border = "rgba({inactive}cc)",\n'
        "        },\n"
        "    },\n"
        "})\n"
    )
    data = lua.encode("utf-8")
    _atomic_write(path, data, 0o600)
    record["last_written_sha256"] = hashlib.sha256(data).hexdigest()


def _reload_swaync() -> bool:
    executable = shutil.which("swaync-client", path="/usr/bin:/bin")
    if not executable:
        return False
    try:
        result = subprocess.run(
            [executable, "--reload-css"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=4,
            check=False,
            shell=False,
            env={"PATH": "/usr/bin:/bin", **{key: os.environ[key] for key in ("HOME", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS") if key in os.environ}},
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def _reload_hyprland() -> bool:
    executable = shutil.which("hyprctl", path="/usr/bin:/bin")
    if not executable or not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return False
    environment = {"PATH": "/usr/bin:/bin", **{key: os.environ[key] for key in ("HOME", "XDG_RUNTIME_DIR", "WAYLAND_DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE") if key in os.environ}}
    try:
        result = subprocess.run(
            [executable, "reload"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
            shell=False,
            env=environment,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AppearanceError("Could not reload Hyprland after updating wallpaper accents.") from exc
    if result.returncode != 0:
        raise AppearanceError("Hyprland rejected the wallpaper accent module; rollback was requested.")
    return True


def _write_fuzzel_config(palette_mode: str, root: Path, state: dict[str, object], palette: dict[str, object] | None = None) -> None:
    path = _user_files()["fuzzel"]
    record = _file_record(state, "fuzzel")
    _ensure_managed_file_unchanged(path, record)
    source = root / "config" / "fuzzel" / "themes" / f"{palette_mode}.ini"
    if not source.is_file() or source.is_symlink():
        raise AppearanceError("The matching Fuzzel palette is missing or unsafe.")

    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    if path.is_symlink():
        raise AppearanceError("Refusing a symlinked Fuzzel configuration.")
    if path.exists():
        try:
            parser.read(path, encoding="utf-8")
        except (OSError, configparser.Error) as exc:
            raise AppearanceError("Could not preserve existing Fuzzel settings.") from exc

    # Fuzzel accepts [main] as an explicit form of its unnamed main section.
    defaults = dict(parser.defaults())
    if defaults:
        parser.defaults().clear()
        if not parser.has_section("main"):
            parser.add_section("main")
        for key, value in defaults.items():
            parser["main"].setdefault(key, value)

    if not parser.has_section("main"):
        parser.add_section("main")
    parser["main"]["icons-enabled"] = "yes"
    parser["main"]["icon-theme"] = "Ouroboros-Arcana"

    theme = configparser.ConfigParser(interpolation=None)
    theme.optionxform = str
    try:
        theme.read(source, encoding="utf-8")
    except (OSError, configparser.Error) as exc:
        raise AppearanceError("The selected Fuzzel palette is invalid.") from exc
    for section in ("colors", "border"):
        if not theme.has_section(section):
            raise AppearanceError(f"The selected Fuzzel palette is missing [{section}].")
        if not parser.has_section(section):
            parser.add_section(section)
        for key, value in theme.items(section):
            parser[section][key] = value

    if palette is not None:
        colors = parser["colors"]
        colors["prompt"] = _fuzzel_color(palette["accent"])
        colors["match"] = _fuzzel_color(palette["accent"])
        colors["selection"] = _fuzzel_color(palette["surface_tint"])
        colors["selection-text"] = _fuzzel_color(palette["foreground"])
        colors["selection-match"] = _fuzzel_color(palette["accent"])
        colors["counter"] = _fuzzel_color(palette["secondary"])
        colors["border"] = _fuzzel_color(palette["accent"])

    from io import StringIO
    output = StringIO()
    parser.write(output)
    data = output.getvalue().encode("utf-8")
    _atomic_write(path, data, 0o600)
    record["last_written_sha256"] = hashlib.sha256(data).hexdigest()


def _write_waybar_fallback_palette(palette_mode: str, root: Path, state: dict[str, object]) -> bool:
    """Update the managed Waybar style without allowing it to block other appearance consumers.

    A stylesheet edited outside Customization is user-owned until explicitly reviewed.
    Preserve it byte-for-byte and report that Waybar alone was skipped; GTK, Qt,
    Fuzzel, SwayNC, Hyprland and Kitty must still be able to apply the same mode.
    """
    path = _user_files()["waybar"]
    record = _file_record(state, "waybar")
    expected = str(record.get("last_written_sha256", ""))

    if path.is_symlink() or (path.exists() and not path.is_file()):
        print("Ouroboros: preserving an unsafe or non-regular Waybar stylesheet; other appearance consumers will continue.")
        return False
    if expected:
        if not path.is_file():
            print("Ouroboros: preserving the user's removed Waybar stylesheet; other appearance consumers will continue.")
            return False
        try:
            current = path.read_bytes()
        except OSError as exc:
            print(f"Ouroboros: preserving an unreadable Waybar stylesheet ({exc}); other appearance consumers will continue.")
            return False
        if hashlib.sha256(current).hexdigest() != expected:
            print("Ouroboros: preserving style.css because it changed outside Customization; GTK/Qt and other appearance consumers will continue.")
            return False

    # Once Waybar Studio preferences exist, the selected Waybar theme owns
    # this stylesheet. System mode follows the global palette; explicit Light
    # or Dark remains an intentional Waybar-only override.
    waybar_state = _safe_user_path(_config_home() / "arch-hyprland-desktop" / "waybar.json")
    if waybar_state.is_symlink():
        print("Ouroboros: preserving the existing Waybar stylesheet because Waybar Studio preferences are symlinked; other appearance consumers will continue.")
        return False
    if waybar_state.is_file():
        from . import waybar as waybar_settings
        try:
            preferences = waybar_settings.load_preferences(
                fonts=waybar_settings.available_fonts(),
                nerd_font=waybar_settings.available_nerd_font(),
            )
            selected_theme = str(preferences["theme"])
            resolved_theme = palette_mode if selected_theme == "system" else selected_theme
            data = waybar_settings.render_style(
                preferences,
                resolved_theme,
                root,
                waybar_settings.available_nerd_font(),
            )
        except (OSError, ValueError, waybar_settings.WaybarSettingsError) as exc:
            print(f"Ouroboros: preserving the existing Waybar stylesheet because its saved preferences could not be rendered: {exc}")
            return False
    else:
        source = root / "config" / "waybar" / "themes" / f"{palette_mode}.css"
        if not source.is_file() or source.is_symlink():
            print("Ouroboros: preserving the existing Waybar stylesheet because the fallback palette is missing or unsafe.")
            return False
        data = source.read_bytes()

    if path.exists() and not expected:
        try:
            current = path.read_bytes()
        except OSError as exc:
            raise AppearanceError("Could not preserve the existing Waybar stylesheet.") from exc
        if current != data:
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            backup = path.with_name(f"{path.name}.backup.{stamp}")
            suffix = 0
            while backup.exists() or backup.is_symlink():
                suffix += 1
                backup = path.with_name(f"{path.name}.backup.{stamp}.{suffix}")
            try:
                shutil.copy2(path, backup)
            except OSError as exc:
                raise AppearanceError("Could not back up the previous Waybar stylesheet; it was left untouched.") from exc
    _atomic_write(path, data, 0o600)
    record["last_written_sha256"] = hashlib.sha256(data).hexdigest()
    return True

def _write_gtk3_settings(mode: str, palette_mode: str, state: dict[str, object]) -> None:
    """Select the bundled widget theme in both GTK generations, preserving other keys."""
    for name in ("gtk3", "gtk4"):
        path = _safe_user_path(_user_files()[name])
        files = state.setdefault("files", {})
        if not isinstance(files, dict):
            raise AppearanceError("The saved appearance file baseline is invalid.")
        # Older releases did not track GTK4 settings.ini. Capture its current
        # pre-migration contents before taking ownership, so rollback and the
        # strict Arcana-key reconciliation remain exact on existing installs.
        if name not in files:
            files[name] = _capture_user_file(path)
        record = _file_record(state, name)
        _ensure_managed_file_unchanged(path, record)
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise AppearanceError(f"Refusing an unsafe {name.upper()} settings file.")
        parser = configparser.ConfigParser(interpolation=None)
        parser.optionxform = str
        if path.exists():
            try:
                parser.read(path, encoding="utf-8")
            except (OSError, configparser.Error) as exc:
                raise AppearanceError(f"Could not preserve the existing {name.upper()} settings.") from exc
        if not parser.has_section("Settings"):
            parser.add_section("Settings")
        parser["Settings"]["gtk-theme-name"] = GTK_THEME
        parser["Settings"]["gtk-application-prefer-dark-theme"] = (
            "true" if palette_mode == "dark" else "false"
        )
        from io import StringIO
        output = StringIO()
        parser.write(output)
        data = output.getvalue().encode("utf-8")
        _atomic_write(path, data, 0o600)
        record["last_written_sha256"] = hashlib.sha256(data).hexdigest()


BRAND_GTK_SETTINGS = (
    ("gtk-icon-theme-name", "Ouroboros-Arcana"),
    ("gtk-cursor-theme-name", "Ouroboros-Cursor"),
    ("gtk-cursor-theme-size", "30"),
)


def _render_gtk_settings_from_baseline(
    record: dict[str, object], theme_name: str, palette_mode: str
) -> bytes:
    """Recreate an earlier managed GTK write from its preserved pre-theme baseline."""
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    if record.get("exists"):
        try:
            original = base64.b64decode(str(record.get("content", "")), validate=True)
            parser.read_string(original.decode("utf-8"))
        except (ValueError, UnicodeError, configparser.Error) as exc:
            raise AppearanceError("The preserved GTK settings baseline is invalid.") from exc
    if not parser.has_section("Settings"):
        parser.add_section("Settings")
    parser["Settings"]["gtk-theme-name"] = theme_name
    parser["Settings"]["gtk-application-prefer-dark-theme"] = (
        "true" if palette_mode == "dark" else "false"
    )
    from io import StringIO
    output = StringIO()
    parser.write(output)
    return output.getvalue().encode("utf-8")


def _merge_gtk_brand_setting(existing: bytes, key: str, value: str) -> bytes:
    """Mirror the brand deployer's conservative INI merge for exact migration checks."""
    try:
        lines = existing.decode("utf-8").splitlines()
    except UnicodeError as exc:
        raise AppearanceError("A GTK settings file is not valid UTF-8.") from exc
    section_start = next(
        (i for i, line in enumerate(lines) if line.strip().casefold() == "[settings]"),
        None,
    )
    if section_start is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines.extend(("[Settings]", f"{key}={value}"))
        return ("\n".join(lines).rstrip() + "\n").encode("utf-8")
    section_end = next(
        (
            i for i in range(section_start + 1, len(lines))
            if lines[i].strip().startswith("[") and lines[i].strip().endswith("]")
        ),
        len(lines),
    )
    output: list[str] = []
    inserted = False
    for line in lines[section_start + 1:section_end]:
        name, separator, _old = line.partition("=")
        if separator and name.strip() == key:
            if not inserted:
                output.append(f"{key}={value}")
                inserted = True
        else:
            output.append(line)
    if not inserted:
        output.append(f"{key}={value}")
    lines[section_start + 1:section_end] = output
    return ("\n".join(lines).rstrip() + "\n").encode("utf-8")


def _previous_managed_gtk_candidates(
    state: dict[str, object], name: str, record: dict[str, object]
) -> list[bytes]:
    """Generate only historical GTK outputs that this controller actually wrote."""
    mode = str(state.get("mode", "system"))
    original_theme = ""
    if record.get("exists"):
        try:
            original = base64.b64decode(str(record.get("content", "")), validate=True)
            original_parser = configparser.ConfigParser(interpolation=None)
            original_parser.optionxform = str
            original_parser.read_string(original.decode("utf-8"))
            original_theme = original_parser.get("Settings", "gtk-theme-name", fallback="")
        except (ValueError, UnicodeError, configparser.Error) as exc:
            raise AppearanceError("The preserved GTK settings baseline is invalid.") from exc
    if not original_theme:
        original_values = state.get("original", {})
        if isinstance(original_values, dict):
            original_theme = _unquote_gvariant(str(original_values.get("gtk-theme", "'Adwaita'")))
    theme_names = [GTK_THEME]
    if mode in {"light", "dark"}:
        theme_names.append("Adwaita")
        palette_modes = [mode]
    else:
        if original_theme:
            theme_names.append(original_theme)
        theme_names.append("Adwaita")
        palette_modes = ["dark", "light"]
    candidates: list[bytes] = []
    seen: set[str] = set()
    for theme_name in theme_names:
        if not theme_name or theme_name in seen:
            continue
        seen.add(theme_name)
        for palette_mode in palette_modes:
            candidates.append(_render_gtk_settings_from_baseline(record, theme_name, palette_mode))
    return candidates


def _managed_gtk_settings(payload: bytes) -> dict[str, str | None] | None:
    """Read only the GTK values owned by Ouroboros, ignoring unrelated preferences."""
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    try:
        parser.read_string(payload.decode("utf-8"))
    except (UnicodeError, configparser.Error):
        return None
    if not parser.has_section("Settings"):
        return None
    settings = parser["Settings"]
    keys = (
        "gtk-theme-name",
        "gtk-application-prefer-dark-theme",
        *(key for key, _value in BRAND_GTK_SETTINGS),
    )
    return {key: settings.get(key, fallback=None) for key in keys}


def reconcile_managed_gtk_settings() -> bool:
    """Adopt the Arcana delta while preserving unrelated GTK preferences.

    Reconciliation compares only keys owned by Ouroboros. This also upgrades
    installations where an older deployer wrote Adwaita before the Arcana
    deployer inserted its three GTK preferences.
    """
    state = _load_state()
    if state is None:
        return False
    changed = False
    for name in ("gtk3", "gtk4"):
        path = _safe_user_path(_user_files()[name])
        record = _file_record(state, name)
        expected_hash = str(record.get("last_written_sha256", ""))
        if not expected_hash:
            continue
        if path.is_symlink():
            raise AppearanceError(f"Refusing a symlinked {name.upper()} settings file.")
        if not path.exists() or not path.is_file():
            raise AppearanceError(f"The managed {name.upper()} settings file disappeared.")
        try:
            info = path.stat()
            if info.st_size > MAX_USER_CONFIG_BYTES:
                raise AppearanceError(f"Refusing an oversized {name.upper()} settings file.")
            data = path.read_bytes()
        except OSError as exc:
            raise AppearanceError(f"Could not inspect {name.upper()} settings after icon deployment.") from exc
        digest = hashlib.sha256(data).hexdigest()
        if digest == expected_hash:
            continue

        matched = False
        for previous in _previous_managed_gtk_candidates(state, name, record):
            if hashlib.sha256(previous).hexdigest() != expected_hash:
                continue
            expected_after_brand = previous
            for key, value in BRAND_GTK_SETTINGS:
                expected_after_brand = _merge_gtk_brand_setting(expected_after_brand, key, value)

            # The brand deployer edits only these three keys. Users may also
            # have changed fonts, animations, or other GTK preferences; those
            # unrelated values must not prevent icon/cursor deployment.
            if (
                _managed_gtk_settings(expected_after_brand)
                == _managed_gtk_settings(data)
            ):
                matched = True
                break
        if not matched:
            raise AppearanceError(
                f"{path.name} has conflicting Ouroboros-managed GTK theme/icon/cursor values; "
                "it was left untouched."
            )
        record["last_written_sha256"] = digest
        changed = True
    if changed:
        _atomic_write(
            _state_file(),
            (json.dumps(state, indent=2, sort_keys=True) + "\n").encode("utf-8"),
        )
    return changed

def _write_qt_palette(
    version: str,
    palette_mode: str,
    root: Path,
    mode: str,
    state: dict[str, object],
    palette: dict[str, object] | None = None,
) -> bool:
    tool = f"qt{version}ct"
    if shutil.which(tool) is None:
        return False
    qt_root = _config_home() / tool
    config_path = qt_root / f"{tool}.conf"
    record = _file_record(state, f"qt{version}")
    previous_palette_path = str(record.get("palette_path", ""))
    previous_config_hash = str(record.get("last_written_sha256", ""))

    source = root / "config" / "qt-colors" / f"{palette_mode}.conf"
    if not source.is_file() or source.is_symlink():
        raise AppearanceError(f"The {tool} color palette is missing or unsafe.")
    # Keep generated palettes in private state, away from user-owned Qt files.
    palette_path = _safe_user_path(_state_file().parent / "generated" / tool / "arch-hyprland.conf")
    palette_data = source.read_bytes()
    if palette is not None:
        theme = configparser.ConfigParser(interpolation=None)
        theme.optionxform = str
        try:
            theme.read_string(palette_data.decode("utf-8"))
            scheme = theme["ColorScheme"]

            def qt_color(color: object) -> str:
                return "#ff" + "".join(f"{channel:02x}" for channel in _hex_rgb(color))

            for key, accent_role in (
                ("active_colors", "accent"),
                ("inactive_colors", "accent"),
                ("disabled_colors", "border"),
            ):
                roles = [item.strip() for item in scheme[key].split(",")]
                if len(roles) < 21 or any(not re.fullmatch(r"#[0-9a-fA-F]{8}", item) for item in roles):
                    raise AppearanceError(f"The {tool} source palette does not contain the expected Qt roles.")
                roles[12] = qt_color(palette[accent_role])
                roles[13] = qt_color(palette["accent_foreground"] if key != "disabled_colors" else palette["foreground"])
                roles[14] = qt_color(palette["secondary"])
                roles[15] = qt_color(palette["accent"])
                roles[20] = qt_color(palette[accent_role])
                # Qt 6.6 adds QPalette::Accent as role 21; Qt 5 has 21 roles.
                if version == "6":
                    accent_role_21 = qt_color(
                        palette["accent"] if key != "disabled_colors" else palette["border"]
                    )
                    if len(roles) == 21:
                        roles.append(accent_role_21)
                    else:
                        roles[21] = accent_role_21
                scheme[key] = ", ".join(roles)
            from io import StringIO
            output = StringIO()
            theme.write(output)
            palette_data = output.getvalue().encode("utf-8")
        except (KeyError, UnicodeError, configparser.Error) as exc:
            raise AppearanceError(f"The {tool} source palette is invalid.") from exc
    _atomic_write(palette_path, palette_data, 0o600)
    record["palette_path"] = str(palette_path)
    record["palette_sha256"] = hashlib.sha256(palette_data).hexdigest()

    if config_path.is_symlink():
        print(f"Ouroboros: preserving symlinked {tool} configuration; wallpaper palette remains available to other consumers.")
        return False

    # A Qt application is allowed to customize its own config (font, style,
    # icon size, toolbar settings, etc.). The only settings Ouroboros owns are
    # the reference to its generated palette and the custom_palette switch.
    # If the file changed since our last write, compare only those two keys.
    # When they still point at the previously installed generated palette, the
    # user's unrelated edits are safe: leave the file byte-for-byte untouched
    # and simply refresh the palette file it already references.
    if previous_config_hash:
        if not config_path.is_file():
            print(f"Ouroboros: preserving the missing {tool} configuration; Qt accent integration is skipped.")
            return False
        try:
            existing_bytes = config_path.read_bytes()
        except OSError as exc:
            print(f"Ouroboros: preserving unreadable {tool} configuration: {exc}")
            return False
        if hashlib.sha256(existing_bytes).hexdigest() != previous_config_hash:
            existing = configparser.ConfigParser(interpolation=None)
            existing.optionxform = str
            try:
                existing.read_string(existing_bytes.decode("utf-8"))
                appearance_section = existing["Appearance"]
                existing_path = appearance_section.get("color_scheme_path", "")
                custom_palette = appearance_section.get("custom_palette", "").strip().lower()
            except (UnicodeError, configparser.Error, KeyError):
                print(f"Ouroboros: {tool} configuration has custom edits that cannot be safely reconciled; it was left untouched.")
                return False
            if (
                previous_palette_path
                and existing_path == previous_palette_path
                and custom_palette in {"true", "1", "yes", "on"}
                and existing_path == str(palette_path)
            ):
                print(f"Ouroboros: preserved custom {tool} preferences; refreshed only its referenced wallpaper palette.")
                return True
            print(f"Ouroboros: preserved custom {tool} palette settings; Qt palette integration was skipped without changing your file.")
            return False

    # The checksum still matches, or this is a new/unmanaged configuration.
    # It is now safe to merge the two Ouroboros-owned keys while preserving all
    # unrelated Qt preferences and sections.
    if config_path.exists() and not config_path.is_file():
        raise AppearanceError(f"Refusing a non-regular {tool} configuration.")
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    if config_path.exists():
        try:
            parser.read(config_path, encoding="utf-8")
        except (OSError, configparser.Error) as exc:
            raise AppearanceError(f"Could not preserve the existing {tool} configuration.") from exc
    if not parser.has_section("Appearance"):
        parser.add_section("Appearance")
    parser["Appearance"]["color_scheme_path"] = str(palette_path)
    parser["Appearance"]["custom_palette"] = "true"
    parser["Appearance"].setdefault("style", "Fusion")
    from io import StringIO
    output = StringIO()
    parser.write(output)
    data = output.getvalue().encode("utf-8")
    _atomic_write(config_path, data, 0o600)
    record["last_written_sha256"] = hashlib.sha256(data).hexdigest()
    return True


def _reload_waybar() -> None:
    """Waybar follows the XDG Settings portal; avoid signalling or restarting it."""
    return


def get_portal_color_scheme(runner: RUNNER = subprocess.run) -> int | None:
    """Read the standardized, read-only XDG Settings portal color-scheme value."""
    base = [
        "gdbus", "call", "--session",
        "--dest", "org.freedesktop.portal.Desktop",
        "--object-path", "/org/freedesktop/portal/desktop",
        "--method",
    ]
    try:
        output = _run(
            base + [
                "org.freedesktop.portal.Settings.ReadOne",
                "org.freedesktop.appearance",
                COLOR_KEY,
            ],
            runner,
        )
    except AppearanceError:
        try:
            output = _run(
                base + [
                    "org.freedesktop.portal.Settings.Read",
                    "org.freedesktop.appearance",
                ],
                runner,
            )
        except AppearanceError:
            return None
        match = re.search(r"['\"]?color-scheme['\"]?\s*:\s*<uint32\s+([0-2])", output)
        return int(match.group(1)) if match else None
    match = re.search(r"\buint32\s+([0-2])\b", output)
    if match:
        return int(match.group(1))
    match = re.search(r"\b([0-2])\b", output)
    return int(match.group(1)) if match else None


def get_mode(runner: RUNNER = subprocess.run) -> str:
    keys = _schema_keys(runner)
    raw = _unquote_gvariant(_gsettings_get(COLOR_KEY, runner)) if COLOR_KEY in keys else "default"
    state = _load_state()
    if state is not None and state.get("mode") in MODE_TO_GSETTINGS:
        return str(state["mode"])
    reverse = {value: key for key, value in MODE_TO_GSETTINGS.items()}
    return reverse.get(raw, "system")


def get_effective_palette_mode(runner: RUNNER = subprocess.run) -> str:
    """Resolve Light/Dark surfaces without changing System/Light/Dark preference."""
    selected = get_mode(runner)
    if selected in {"light", "dark"}:
        return selected
    portal = get_portal_color_scheme(runner)
    if portal == 1:
        return "dark"
    if portal == 2:
        return "light"
    state = _load_state()
    original = state.get("original", {}) if isinstance(state, dict) else {}
    theme = _unquote_gvariant(str(original.get("gtk-theme", ""))).lower() if isinstance(original, dict) else ""
    return "dark" if "dark" in theme else "light"


def set_mode(mode: str, *, runner: RUNNER = subprocess.run, root: Path | None = None) -> dict[str, object]:
    if mode not in MODE_TO_GSETTINGS:
        raise ValueError("mode must be system, light or dark")
    keys = _schema_keys(runner)
    state = _ensure_state(keys, runner)
    project_root = root or Path(__file__).resolve().parents[2]

    # Snapshot the current state, not just the first-run baseline, so a failed
    # partial update can restore the exact mode the user was already viewing.
    current_gsettings = {
        key: _gsettings_get(key, runner)
        for key in (COLOR_KEY, "gtk-theme")
        if key in keys
    }
    current_files = {
        name: _capture_user_file(path)
        for name, path in _user_files().items()
    }
    palette_paths = {
        version: _state_file().parent / "generated" / f"qt{version}ct" / "arch-hyprland.conf"
        for version in ("5", "6")
    }
    current_palettes = {
        version: _capture_user_file(path)
        for version, path in palette_paths.items()
    }
    state_before = copy.deepcopy(state)

    try:
        palette_mode = _apply_gsettings(mode, keys, state, runner)
        wallpaper_palette = _load_wallpaper_palette(palette_mode)
        _write_gtk3_settings(mode, palette_mode, state)
        _write_fuzzel_config(palette_mode, project_root, state, wallpaper_palette)
        waybar_updated = _write_waybar_fallback_palette(palette_mode, project_root, state)
        qt5 = _write_qt_palette("5", palette_mode, project_root, mode, state, wallpaper_palette)
        qt6 = _write_qt_palette("6", palette_mode, project_root, mode, state, wallpaper_palette)
        if wallpaper_palette is not None:
            _write_gtk_accent_css(wallpaper_palette, state)
            _write_swaync_css(wallpaper_palette, state)
            _write_hyprland_palette(wallpaper_palette, state)
            _write_kitty_accent(wallpaper_palette, state)
        else:
            for name in ("gtk3_css", "gtk4_css", "swaync", "hyprland_palette", "kitty_config", "kitty_accent"):
                _restore_user_file(_user_files()[name], state, name)
        state["mode"] = mode
        _atomic_write(_state_file(), (json.dumps(state, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    except Exception:
        for key, value in current_gsettings.items():
            try:
                _gsettings_set(key, value, runner)
            except AppearanceError:
                pass
        for name, path in _user_files().items():
            try:
                _restore_captured_file(path, current_files[name])
            except (AppearanceError, OSError):
                pass
        for version, path in palette_paths.items():
            try:
                _restore_captured_file(path, current_palettes[version])
            except (AppearanceError, OSError):
                pass
        state.clear()
        state.update(state_before)
        raise

    _reload_waybar()
    portal = get_portal_color_scheme(runner)
    if wallpaper_palette is not None:
        _reload_swaync()
        _reload_hyprland()
    return {
        "mode": mode,
        "palette": palette_mode,
        "portal": portal,
        "qt5": qt5,
        "qt6": qt6,
        "wallpaper_accents": wallpaper_palette is not None,
        "waybar_updated": waybar_updated,
    }


def ensure_default_mode(*, runner: RUNNER = subprocess.run, root: Path | None = None) -> dict[str, object]:
    """Apply the dark first-run profile once, without replacing a saved user choice."""
    state = _load_state()
    if state is not None:
        mode = state.get("mode")
        if mode not in MODE_TO_GSETTINGS:
            raise AppearanceError("The saved appearance preference is invalid.")
        return {"mode": mode, "changed": False}
    result = set_mode("dark", runner=runner, root=root)
    result["changed"] = True
    return result


def _apply_hyprland_palette_live(
    palette: dict[str, object],
    runner: RUNNER = subprocess.run,
) -> bool:
    """Update only live border colors through the Lua provider; never reload Hyprland."""
    executable = shutil.which("hyprctl", path="/usr/bin:/bin")
    if not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return False
    if not executable:
        raise AppearanceError("Hyprland is active, but hyprctl is unavailable.")
    accent = "".join(f"{channel:02x}" for channel in _hex_rgb(palette["accent"]))
    secondary = "".join(f"{channel:02x}" for channel in _hex_rgb(palette["secondary"]))
    inactive = "".join(f"{channel:02x}" for channel in _hex_rgb(palette["border"]))
    # Ouroboros uses Hyprland's Lua config provider, so 'keyword' is not valid
    # here. 'eval' merges only the color fields into the live configuration.
    expression = (
        "hl.config({ general = { col = { "
        f'active_border = {{ colors = {{ "rgba({accent}ff)", "rgba({secondary}ff)" }}, angle = 45 }}, '
        f'inactive_border = "rgba({inactive}cc)" '
        "} } })"
    )
    environment = {
        "PATH": "/usr/bin:/bin",
        **{key: os.environ[key] for key in (
            "HOME", "XDG_RUNTIME_DIR", "WAYLAND_DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE"
        ) if key in os.environ},
    }
    try:
        result = runner(
            [executable, "eval", expression],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
            shell=False,
            env=environment,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AppearanceError("Could not update the live Hyprland border palette.") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "Hyprland rejected the Lua palette update.").strip()
        raise AppearanceError(detail[:300])
    return True


def apply_wallpaper_palette(
    palette: object,
    *,
    runner: RUNNER = subprocess.run,
    root: Path | None = None,
) -> dict[str, object]:
    """Apply wallpaper accents without changing the user's color-scheme preference."""
    keys = _schema_keys(runner)
    state = _ensure_state(keys, runner)
    selected_mode = get_mode(runner)
    palette_mode = get_effective_palette_mode(runner)
    normalized = _wallpaper_palette_for_mode(palette, palette_mode)
    project_root = root or Path(__file__).resolve().parents[2]
    current_files = {name: _capture_user_file(path) for name, path in _user_files().items()}
    palette_paths = {
        version: _state_file().parent / "generated" / f"qt{version}ct" / "arch-hyprland.conf"
        for version in ("5", "6")
    }
    current_palettes = {version: _capture_user_file(path) for version, path in palette_paths.items()}
    state_before = copy.deepcopy(state)
    signature = {
        key: normalized[key]
        for key in ("mode", "accent", "secondary", "surface_tint", "border", "focus", "foreground", "accent_foreground")
    }
    palette_changed = state.get("wallpaper_palette_signature") != signature
    hyprland_update_error = ""
    try:
        _write_gtk_accent_css(normalized, state)
        _write_fuzzel_config(palette_mode, project_root, state, normalized)
        qt5 = _write_qt_palette("5", palette_mode, project_root, selected_mode, state, normalized)
        qt6 = _write_qt_palette("6", palette_mode, project_root, selected_mode, state, normalized)
        swaync_css_changed = _write_swaync_css(normalized, state)
        _write_hyprland_palette(normalized, state)
        _write_kitty_accent(normalized, state)
        state["mode"] = selected_mode
        _atomic_write(_state_file(), (json.dumps(state, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    except Exception:
        for name, path in _user_files().items():
            try:
                _restore_captured_file(path, current_files[name])
            except (AppearanceError, OSError):
                pass
        for version, path in palette_paths.items():
            try:
                _restore_captured_file(path, current_palettes[version])
            except (AppearanceError, OSError):
                pass
        state.clear()
        state.update(state_before)
        raise
    # CSS reloads are narrowly scoped and happen only when the generated
    # SwayNC stylesheet actually changed. Hyprland receives a targeted Lua
    # config merge; a full compositor reload is deliberately never requested.
    swaync_reloaded = _reload_swaync() if swaync_css_changed else False
    hyprland_updated_live = False
    if palette_changed:
        try:
            hyprland_updated_live = _apply_hyprland_palette_live(normalized, runner)
        except AppearanceError as exc:
            # Keep the previous signature so a later wallpaper event retries.
            hyprland_update_error = str(exc)
        else:
            state["wallpaper_palette_signature"] = signature
            _atomic_write(_state_file(), (json.dumps(state, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    return {
        "mode": selected_mode,
        "palette": palette_mode,
        "qt5": qt5,
        "qt6": qt6,
        "swaync_reloaded": swaync_reloaded,
        "hyprland_reloaded": False,
        "hyprland_updated_live": hyprland_updated_live,
        "hyprland_update_error": hyprland_update_error,
        "restart_gtk_apps": True,
        "restart_qt_apps": True,
        "fuzzel_next_launch": True,
        "portal_palette_source_updated": True,
        "kitty_next_launch": True,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--get", action="store_true", help="show the current preference")
    group.add_argument("--set", choices=tuple(MODE_TO_GSETTINGS), help="set the global preference")
    group.add_argument("--ensure-default", action="store_true", help="apply the dark first-run profile only when no preference has been saved")
    group.add_argument("--refresh", action="store_true", help="reapply the saved appearance and refresh supported desktop themes")
    args = parser.parse_args(argv)
    try:
        if args.get:
            mode = get_mode()
            print(f"Appearance: {mode}")
            portal = get_portal_color_scheme()
            print(f"XDG portal color-scheme: {portal if portal is not None else 'unavailable'}")
            return 0
        if args.refresh:
            reconcile_managed_gtk_settings()
            mode = get_mode()
            result = set_mode(mode)
            print(f"Reapplied the saved {result['mode']} appearance; resolved palette: {result['palette']}.")
            print(f"GTK theme: {GTK_THEME}. Some already-open GTK/Qt applications may need restarting.")
            if not result.get("waybar_updated", True):
                print("Waybar stylesheet was preserved because it contains changes outside Customization; the other appearance components were refreshed.")
            return 0
        if args.ensure_default:
            result = ensure_default_mode()
            if result["changed"]:
                print("First-run dark appearance profile applied.")
            else:
                print(f"Existing appearance preference preserved: {result['mode']}.")
            return 0
        result = set_mode(args.set)
        print(f"Appearance preference set to {result['mode']}; resolved palette: {result['palette']}.")
        print(f"XDG portal color-scheme: {result['portal'] if result['portal'] is not None else 'not readable yet'}.")
        print(f"Qt integration configured: qt5ct={result['qt5']}, qt6ct={result['qt6']}.")
        print("GTK3 and project GTK/Waybar themes update live where supported; some apps need restarting.")
        print("Unsupported applications keep their own appearance.")
        return 0
    except (AppearanceError, OSError, ValueError) as exc:
        print(f"Appearance update failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
