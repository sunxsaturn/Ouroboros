#!/usr/bin/env python3
"""Persist and apply the user's System / Light / Dark appearance preference."""
from __future__ import annotations

import argparse
import copy
import base64
import configparser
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
    protected = Path("/mnt/storage")
    if candidate == protected or protected in candidate.parents:
        raise AppearanceError("Refusing to access or modify the protected /mnt/storage path.")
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
    if resolved == protected or protected in resolved.parents:
        raise AppearanceError("Refusing to access or modify the protected /mnt/storage path.")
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
        "qt5": config / "qt5ct" / "qt5ct.conf",
        "qt6": config / "qt6ct" / "qt6ct.conf",
        "fuzzel": config / "fuzzel" / "fuzzel.ini",
        "waybar": config / "waybar" / "style.css",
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
        # GTK3 dark preference is handled in its settings.ini; GTK4 consumes
        # color-scheme through the desktop settings portal.
        if "gtk-theme" in keys:
            desired["gtk-theme"] = "'Adwaita'"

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


def _write_fuzzel_config(palette_mode: str, root: Path, state: dict[str, object]) -> None:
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

    from io import StringIO
    output = StringIO()
    parser.write(output)
    data = output.getvalue().encode("utf-8")
    _atomic_write(path, data, 0o600)
    record["last_written_sha256"] = hashlib.sha256(data).hexdigest()


def _write_waybar_fallback_palette(palette_mode: str, root: Path, state: dict[str, object]) -> None:
    path = _user_files()["waybar"]
    record = _file_record(state, "waybar")
    _ensure_managed_file_unchanged(path, record)

    # Once Waybar Studio preferences exist, the selected Waybar theme owns
    # this stylesheet. System mode follows the global palette; explicit Light
    # or Dark remains an intentional Waybar-only override.
    config_root_value = os.environ.get("XDG_CONFIG_HOME")
    config_root = Path(config_root_value) if config_root_value else _home() / ".config"
    waybar_state = config_root / "arch-hyprland-desktop" / "waybar.json"
    if waybar_state.is_symlink():
        raise AppearanceError("Refusing a symlinked Waybar Studio preference file.")
    if waybar_state.is_file():
        try:
            from . import waybar as waybar_settings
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
            raise AppearanceError(f"Could not synchronize the saved Waybar theme: {exc}") from exc
    else:
        source = root / "config" / "waybar" / "themes" / f"{palette_mode}.css"
        if not source.is_file() or source.is_symlink():
            raise AppearanceError("The matching Waybar fallback palette is missing or unsafe.")
        data = source.read_bytes()
    _atomic_write(path, data, 0o600)
    record["last_written_sha256"] = hashlib.sha256(data).hexdigest()


def _write_gtk3_settings(mode: str, palette_mode: str, state: dict[str, object]) -> None:
    path = _safe_user_path(_user_files()["gtk3"])
    record = _file_record(state, "gtk3")
    _ensure_managed_file_unchanged(path, record)
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    if path.is_symlink():
        raise AppearanceError("Refusing a symlinked GTK3 settings file.")
    if path.exists():
        try:
            parser.read(path, encoding="utf-8")
        except (OSError, configparser.Error) as exc:
            raise AppearanceError("Could not preserve existing GTK3 settings.") from exc
    if not parser.has_section("Settings"):
        parser.add_section("Settings")
    if mode == "system":
        original_files = state.get("files", {})
        original_gtk = original_files.get("gtk3", {}) if isinstance(original_files, dict) else {}
        original_theme = ""
        if isinstance(original_gtk, dict) and original_gtk.get("exists"):
            try:
                original_data = base64.b64decode(str(original_gtk.get("content", "")), validate=True)
                original_parser = configparser.ConfigParser(interpolation=None)
                original_parser.read_string(original_data.decode("utf-8"))
                if original_parser.has_section("Settings"):
                    original_theme = original_parser.get("Settings", "gtk-theme-name", fallback="")
            except (ValueError, UnicodeError, configparser.Error):
                original_theme = ""
        if not original_theme:
            original_values = state.get("original", {})
            if isinstance(original_values, dict):
                original_theme = _unquote_gvariant(str(original_values.get("gtk-theme", "'Adwaita'")))
        parser["Settings"]["gtk-theme-name"] = original_theme or "Adwaita"
    else:
        parser["Settings"]["gtk-theme-name"] = "Adwaita"
    parser["Settings"]["gtk-application-prefer-dark-theme"] = "true" if palette_mode == "dark" else "false"
    from io import StringIO
    output = StringIO()
    parser.write(output)
    data = output.getvalue().encode("utf-8")
    _atomic_write(path, data, 0o600)
    record["last_written_sha256"] = hashlib.sha256(data).hexdigest()


def _write_qt_palette(version: str, palette_mode: str, root: Path, mode: str, state: dict[str, object]) -> bool:
    tool = f"qt{version}ct"
    if shutil.which(tool) is None:
        return False
    qt_root = _config_home() / tool
    config_path = qt_root / f"{tool}.conf"
    record = _file_record(state, f"qt{version}")

    source = root / "config" / "qt-colors" / f"{palette_mode}.conf"
    if not source.is_file() or source.is_symlink():
        raise AppearanceError(f"The {tool} color palette is missing or unsafe.")
    # Keep generated palettes in private state, away from user-owned Qt files.
    palette_path = _safe_user_path(_state_file().parent / "generated" / tool / "arch-hyprland.conf")
    palette_data = source.read_bytes()
    _atomic_write(palette_path, palette_data, 0o600)
    record["palette_path"] = str(palette_path)
    record["palette_sha256"] = hashlib.sha256(palette_data).hexdigest()

    _ensure_managed_file_unchanged(config_path, record)
    if config_path.is_symlink():
        raise AppearanceError(f"Refusing a symlinked {tool} configuration.")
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
        _write_gtk3_settings(mode, palette_mode, state)
        _write_fuzzel_config(palette_mode, project_root, state)
        _write_waybar_fallback_palette(palette_mode, project_root, state)
        qt5 = _write_qt_palette("5", palette_mode, project_root, mode, state)
        qt6 = _write_qt_palette("6", palette_mode, project_root, mode, state)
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
    return {
        "mode": mode,
        "palette": palette_mode,
        "portal": portal,
        "qt5": qt5,
        "qt6": qt6,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--get", action="store_true", help="show the current preference")
    group.add_argument("--set", choices=tuple(MODE_TO_GSETTINGS), help="set the global preference")
    args = parser.parse_args(argv)
    try:
        if args.get:
            mode = get_mode()
            print(f"Appearance: {mode}")
            portal = get_portal_color_scheme()
            print(f"XDG portal color-scheme: {portal if portal is not None else 'unavailable'}")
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
