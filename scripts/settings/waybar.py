"""Validated, user-local Waybar preferences and transactional rendering."""
from __future__ import annotations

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
PROTECTED = Path("/mnt/storage")


class WaybarSettingsError(RuntimeError):
    """A Waybar setting could not be safely loaded or applied."""


def default_preferences() -> dict[str, object]:
    return {
        "theme": "system",
        "position": "top",
        "thickness": 36,
        "spacing": 8,
        "font_family": "Noto Sans",
        "font_size": 13,
        "icon_style": "text",
        "show_cpu": True,
        "show_memory": True,
        "show_tray": True,
    }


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
    if theme not in THEMES:
        raise WaybarSettingsError("Theme must be System, Light or Dark.")
    if position not in POSITIONS:
        raise WaybarSettingsError("Position must be Top, Bottom, Left or Right.")
    if icon_style not in ICON_STYLES:
        raise WaybarSettingsError("Icon style must be Text or Nerd Font.")
    if icon_style == "nerd" and nerd_font is None:
        raise WaybarSettingsError("Nerd Font icons are unavailable; install a Symbols Nerd Font first.")
    normalized: dict[str, object] = dict(defaults)
    normalized.update(value)
    for name, minimum, maximum in (
        ("thickness", 24, 80),
        ("spacing", 0, 32),
        ("font_size", 9, 24),
    ):
        number = normalized[name]
        if isinstance(number, bool) or not isinstance(number, int) or not minimum <= number <= maximum:
            raise WaybarSettingsError(f"{name.replace('_', ' ').title()} must be between {minimum} and {maximum}.")
    for name in ("show_cpu", "show_memory", "show_tray"):
        if not isinstance(normalized[name], bool):
            raise WaybarSettingsError(f"{name} must be enabled or disabled.")
    if not re.fullmatch(r"[A-Za-z0-9 ]+", selected_font):
        raise WaybarSettingsError("The selected font name contains unsupported characters.")
    return normalized


def _home_path(home: Path | None = None) -> Path:
    try:
        value = home if home is not None else Path.home()
        resolved = value.resolve(strict=True)
    except OSError as exc:
        raise WaybarSettingsError("The user's home directory is unavailable.") from exc
    if resolved == PROTECTED or PROTECTED in resolved.parents:
        raise WaybarSettingsError("Refusing to use the protected /mnt/storage path.")
    return resolved


def _safe_path(path: Path, home: Path) -> Path:
    absolute = Path(os.path.abspath(os.fspath(path)))
    if absolute == PROTECTED or PROTECTED in absolute.parents:
        raise WaybarSettingsError("Refusing to access or modify the protected /mnt/storage path.")
    if absolute == home or home not in absolute.parents:
        raise WaybarSettingsError("Refusing a Waybar settings path outside the user's home.")
    current = home
    for component in absolute.relative_to(home).parts:
        current = current / component
        if current.is_symlink():
            raise WaybarSettingsError("Refusing a symlink in the Waybar settings path.")
    resolved = absolute.resolve(strict=False)
    if resolved == PROTECTED or PROTECTED in resolved.parents:
        raise WaybarSettingsError("Refusing to access or modify the protected /mnt/storage path.")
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


def load_preferences(
    home: Path | None = None,
    fonts: Iterable[str] | None = None,
    nerd_font: str | None = None,
) -> dict[str, object]:
    current_home = _home_path(home)
    _config, _style, state_path = _paths(current_home)
    raw = _read_regular(state_path)
    if raw is None:
        return normalize_preferences(default_preferences(), fonts, nerd_font)
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise WaybarSettingsError("Saved Waybar preferences are invalid; no settings were changed.") from exc
    if not isinstance(value, dict) or value.get("schema") != 1:
        raise WaybarSettingsError("Saved Waybar preferences use an unsupported schema.")
    payload = {key: item for key, item in value.items() if key != "schema"}
    return normalize_preferences(payload, fonts, nerd_font)


def _resolved_theme(theme: str) -> str:
    if theme in {"light", "dark"}:
        return theme
    mode = appearance.get_mode()
    if mode in {"light", "dark"}:
        return mode
    portal_mode = appearance.get_portal_color_scheme()
    # XDG Settings portal: 1 = prefer dark, 2 = prefer light.
    return "light" if portal_mode == 2 else "dark"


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
    if preferences["icon_style"] == "nerd":
        if not nerd_font:
            raise WaybarSettingsError("Nerd Font icons are unavailable.")
        css += (
            "\n/* Optional Nerd Font glyphs for CPU and memory modules. */\n"
            f'#cpu, #memory {{ font-family: "{nerd_font}", "{family}", sans-serif; }}\n'
        )
    return css.encode("utf-8")


def _insert_module(modules: list[str], name: str, anchors: tuple[str, ...]) -> None:
    if name in modules:
        return
    index = next((modules.index(anchor) for anchor in anchors if anchor in modules), len(modules))
    modules.insert(index, name)


def _update_config(config: dict[str, object], preferences: dict[str, object]) -> dict[str, object]:
    result = dict(config)
    sections = ("modules-left", "modules-center", "modules-right")
    for section in sections:
        values = result.get(section)
        if not isinstance(values, list) or any(not isinstance(item, str) for item in values):
            raise WaybarSettingsError(f"The existing Waybar {section} list is invalid.")
        if len(values) != len(set(values)):
            raise WaybarSettingsError(f"The existing Waybar {section} contains duplicate modules.")
        result[section] = list(values)
    all_modules = [module for section in sections for module in result[section]]
    for required in ("hyprland/workspaces", "clock", "custom/audio"):
        if all_modules.count(required) != 1:
            raise WaybarSettingsError(
                f"The existing Waybar config must retain exactly one {required} module; it was left unchanged."
            )
    right = result["modules-right"]
    # The project's audio selector remains a required baseline module.
    if "custom/audio" not in right:
        raise WaybarSettingsError("The existing Waybar audio selector must remain in modules-right.")
    controls = {
        "cpu": bool(preferences["show_cpu"]),
        "memory": bool(preferences["show_memory"]),
        "tray": bool(preferences["show_tray"]),
    }
    # These optional modules are managed only in modules-right, even if an
    # older hand-edited config placed one in another section.
    for section in ("modules-left", "modules-center"):
        result[section] = [
            item for item in result[section] if item not in controls
        ]
    for name, enabled in controls.items():
        if not enabled:
            result["modules-right"] = [
                item for item in result["modules-right"] if item != name
            ]
    right = result["modules-right"]
    if controls["cpu"]:
        _insert_module(right, "cpu", ("memory", "custom/audio", "tray"))
    if controls["memory"]:
        _insert_module(right, "memory", ("custom/audio", "tray"))
    if controls["tray"]:
        _insert_module(right, "tray", ())
    for name in ("cpu", "memory"):
        module = result.get(name, {})
        if not isinstance(module, dict):
            raise WaybarSettingsError(f"The existing Waybar {name} module configuration is invalid.")
        module = dict(module)
        if preferences["icon_style"] == "nerd":
            module["format"] = " {usage}%" if name == "cpu" else " {}%"
        else:
            module["format"] = "CPU {usage}%" if name == "cpu" else "RAM {}%"
        result[name] = module
    tray = result.get("tray", {})
    if not isinstance(tray, dict):
        raise WaybarSettingsError("The existing Waybar tray module configuration is invalid.")
    if controls["tray"] and not tray:
        tray = {"spacing": 8}
    result["tray"] = dict(tray)
    position = str(preferences["position"])
    result["position"] = position
    result["spacing"] = int(preferences["spacing"])
    # Applying settings relies on SIGUSR2 to reload the bar in place.
    result["on-sigusr2"] = "reload"
    if position in {"top", "bottom"}:
        result["height"] = int(preferences["thickness"])
        result.pop("width", None)
    else:
        result["width"] = int(preferences["thickness"])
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


def _publish(files: dict[Path, tuple[bytes, int]], home: Path) -> tuple[Path, ...]:
    snapshots: dict[Path, tuple[bytes | None, int]] = {}
    backups: list[Path] = []
    staged: dict[Path, Path] = {}
    for path in files:
        _safe_path(path, home)
        original = _read_regular(path)
        mode = 0o644
        if original is not None:
            mode = stat.S_IMODE(path.stat().st_mode)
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
    state = {"schema": 1, **preferences}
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
