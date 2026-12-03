"""Safe user-facing SDDM discovery, preview and narrowly scoped apply client."""
from __future__ import annotations

import argparse
import configparser
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


THEME_ROOT = Path("/usr/share/sddm/themes")
SYSTEM_CONFIG = Path("/etc/sddm.conf")
SYSTEM_CONFIG_DIR = Path("/etc/sddm.conf.d")
CURSOR_ROOT = Path("/usr/share/icons")
HELPER = Path("/usr/libexec/ouroboros-sddm-settings")
MAX_CONFIG_BYTES = 256 * 1024
THEME_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")
SAFE_CONFIG_RE = re.compile(r"[A-Za-z0-9_.-]{1,64}\Z")
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}


class SDDMSettingsError(RuntimeError):
    """A validation, discovery, preview or apply failure."""


@dataclass(frozen=True)
class Theme:
    name: str
    display_name: str
    path: Path
    config_file: str
    background_section: str | None
    background_key: str | None

    @property
    def supports_background(self) -> bool:
        return self.background_section is not None and self.background_key is not None


def _read_ini(path: Path) -> configparser.ConfigParser:
    if path.is_symlink() or not path.is_file():
        raise SDDMSettingsError(f"Refusing an unsafe or missing configuration file: {path.name}")
    if path.stat().st_size > MAX_CONFIG_BYTES:
        raise SDDMSettingsError(f"Configuration file is too large: {path.name}")
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str
    try:
        parser.read_string(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, configparser.Error) as exc:
        raise SDDMSettingsError(f"Could not parse {path.name}: {exc}") from exc
    return parser


def _theme_config_name(metadata: configparser.ConfigParser) -> str:
    try:
        name = metadata.get("SddmGreeterTheme", "ConfigFile", fallback="theme.conf")
    except configparser.Error as exc:
        raise SDDMSettingsError("Theme metadata has an invalid configuration filename.") from exc
    if not SAFE_CONFIG_RE.fullmatch(name) or name in {".", ".."}:
        raise SDDMSettingsError("Theme metadata names an unsafe configuration file.")
    return name


def _background_key(config_path: Path) -> tuple[str | None, str | None]:
    if not config_path.exists():
        return None, None
    if config_path.is_symlink() or not config_path.is_file():
        raise SDDMSettingsError("Theme configuration is not a regular file.")
    parser = _read_ini(config_path)
    for section in parser.sections():
        for key in parser.options(section):
            if key.casefold() == "background":
                return section, key
    return None, None


def list_themes() -> list[Theme]:
    """List only real installed SDDM theme directories with valid metadata."""
    if THEME_ROOT.is_symlink() or not THEME_ROOT.is_dir():
        return []
    themes: list[Theme] = []
    try:
        directories = sorted(THEME_ROOT.iterdir(), key=lambda item: item.name.casefold())
    except OSError as exc:
        raise SDDMSettingsError(f"Could not list installed SDDM themes: {exc}") from exc
    for directory in directories:
        # The installer preserves replaced managed themes as sibling directories
        # named <theme>.backup.<timestamp>. They are recovery artifacts, not
        # selectable themes; showing them creates duplicate display names and
        # can accidentally activate a backup copy.
        if (
            not THEME_NAME_RE.fullmatch(directory.name)
            or ".backup." in directory.name.casefold()
            or directory.is_symlink()
            or not directory.is_dir()
        ):
            continue
        metadata_path = directory / "metadata.desktop"
        if metadata_path.is_symlink() or not metadata_path.is_file():
            continue
        try:
            metadata = _read_ini(metadata_path)
            if not metadata.has_section("SddmGreeterTheme"):
                continue
            config_file = _theme_config_name(metadata)
            display = metadata.get("SddmGreeterTheme", "Name", fallback=directory.name).strip()
            if not display or len(display) > 120:
                display = directory.name
            section, key = _background_key(directory / config_file)
            themes.append(Theme(directory.name, display, directory, config_file, section, key))
        except (SDDMSettingsError, configparser.Error, OSError):
            continue
    return themes


def available_fonts() -> list[str]:
    executable = shutil.which("fc-list", path="/usr/bin:/bin")
    if not executable:
        return []
    try:
        result = subprocess.run(
            [executable, "--format=%{family}\n"],
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
            timeout=8, check=False, shell=False,
            env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    if result.returncode != 0:
        return []
    values: set[str] = set()
    for line in result.stdout.splitlines():
        for family in line.split(","):
            family = family.strip()
            if family and len(family) <= 100 and "\n" not in family and "\r" not in family:
                values.add(family)
    return sorted(values, key=str.casefold)


def available_cursor_themes() -> list[str]:
    if CURSOR_ROOT.is_symlink() or not CURSOR_ROOT.is_dir():
        return []
    try:
        return sorted(
            (
                path.name for path in CURSOR_ROOT.iterdir()
                if THEME_NAME_RE.fullmatch(path.name)
                and not path.is_symlink() and path.is_dir()
                and (path / "index.theme").is_file()
                and not (path / "index.theme").is_symlink()
            ),
            key=str.casefold,
        )
    except OSError:
        return []


def current_settings() -> dict[str, str]:
    """Read current merged local SDDM values without editing any system file."""
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str
    candidates: list[Path] = []
    if SYSTEM_CONFIG_DIR.is_dir() and not SYSTEM_CONFIG_DIR.is_symlink():
        candidates.extend(sorted(SYSTEM_CONFIG_DIR.glob("*.conf")))
    if SYSTEM_CONFIG.exists() and not SYSTEM_CONFIG.is_symlink():
        candidates.append(SYSTEM_CONFIG)
    for path in candidates:
        try:
            if path.is_file() and path.stat().st_size <= MAX_CONFIG_BYTES:
                parser.read(path, encoding="utf-8")
        except (OSError, UnicodeError, configparser.Error):
            continue
    result = {}
    if parser.has_section("Theme"):
        for key in ("Current", "Font", "CursorTheme", "CursorSize"):
            result[key] = parser.get("Theme", key, fallback="")
    return result


def _validate_user_request(settings: dict[str, object]) -> dict[str, object]:
    expected = {"theme", "font", "cursor_theme", "cursor_size", "background"}
    if not isinstance(settings, dict) or set(settings) != expected:
        raise SDDMSettingsError("The Login Screen request has an invalid schema.")
    theme = settings["theme"]
    font = settings["font"]
    cursor = settings["cursor_theme"]
    size = settings["cursor_size"]
    background = settings["background"]
    if not isinstance(theme, str) or not THEME_NAME_RE.fullmatch(theme):
        raise SDDMSettingsError("Choose an installed SDDM theme.")
    if not isinstance(font, str) or len(font) > 100 or any(char in font for char in "\r\n"):
        raise SDDMSettingsError("The selected font name is invalid.")
    if not isinstance(cursor, str) or (cursor and not THEME_NAME_RE.fullmatch(cursor)):
        raise SDDMSettingsError("The selected cursor theme is invalid.")
    if isinstance(size, bool) or not isinstance(size, int) or not 16 <= size <= 64:
        raise SDDMSettingsError("Cursor size must be between 16 and 64.")
    if not isinstance(background, str) or len(background) > 4096 or any(char in background for char in "\r\n"):
        raise SDDMSettingsError("The background path is invalid.")
    if background:
        path = Path(background)
        if not path.is_absolute() or path.suffix.casefold() not in IMAGE_SUFFIXES:
            raise SDDMSettingsError("Choose a PNG, JPEG or WebP image.")
        if Path("/mnt/storage") == path or Path("/mnt/storage") in path.parents:
            raise SDDMSettingsError("The protected /mnt/storage path cannot be used.")
    return dict(settings)


def preview_theme(name: str) -> int:
    """Launch SDDM's isolated greeter test mode; never invoke the live daemon."""
    if not isinstance(name, str) or not THEME_NAME_RE.fullmatch(name):
        raise SDDMSettingsError("Choose an installed theme before previewing.")
    matches = {theme.name: theme for theme in list_themes()}
    theme = matches.get(name)
    if theme is None:
        raise SDDMSettingsError("That SDDM theme is not installed.")
    executable = (
        shutil.which("sddm-greeter-qt6", path="/usr/bin:/bin")
        or shutil.which("sddm-greeter", path="/usr/bin:/bin")
    )
    if not executable:
        raise SDDMSettingsError("No supported SDDM greeter test executable is installed.")
    try:
        process = subprocess.Popen(
            [executable, "--test-mode", "--theme", str(theme.path)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, shell=False, start_new_session=True,
            env={key: value for key, value in os.environ.items()
                 if key in {"HOME", "PATH", "DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY",
                            "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS", "LANG",
                            "LC_ALL", "QT_QPA_PLATFORM", "QT_SCALE_FACTOR"}},
        )
    except OSError as exc:
        raise SDDMSettingsError(f"Could not start the SDDM test-mode preview: {exc}") from exc
    return process.pid


def _run_privileged(action: str, payload: dict[str, object] | None = None) -> str:
    if action not in {"apply", "restore"}:
        raise SDDMSettingsError("Unknown privileged Settings action.")
    if not HELPER.is_file() or HELPER.is_symlink() or not os.access(HELPER, os.X_OK):
        raise SDDMSettingsError(
            "The restricted SDDM helper is not installed. Install it through the Ouroboros system installer first."
        )
    pkexec = shutil.which("pkexec", path="/usr/bin:/bin")
    if not pkexec:
        raise SDDMSettingsError("pkexec is not installed; the Polkit authorization service is required.")
    try:
        result = subprocess.run(
            [pkexec, str(HELPER), action],
            input=(json.dumps(payload, ensure_ascii=False) + "\n") if payload is not None else "",
            capture_output=True, text=True,
            timeout=60, check=False, shell=False,
            env={key: value for key, value in os.environ.items()
                 if key in {"HOME", "DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY",
                            "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS", "LANG", "LC_ALL"}},
        )
    except subprocess.TimeoutExpired as exc:
        raise SDDMSettingsError("The SDDM authorization or update timed out.") from exc
    except OSError as exc:
        raise SDDMSettingsError(f"Could not request SDDM authorization: {exc}") from exc
    output = (result.stdout or "").strip()
    error = (result.stderr or "").strip()
    if result.returncode != 0:
        detail = error or output or f"pkexec exited with status {result.returncode}"
        raise SDDMSettingsError(detail[-1200:])
    return output or "The SDDM settings operation completed."


def apply_settings(settings: dict[str, object]) -> str:
    request = _validate_user_request(settings)
    themes = {theme.name: theme for theme in list_themes()}
    theme = themes.get(str(request["theme"]))
    if theme is None:
        raise SDDMSettingsError("The selected SDDM theme is no longer installed.")
    if request["font"] and str(request["font"]) not in available_fonts():
        raise SDDMSettingsError("The selected font is not installed.")
    if request["cursor_theme"] and str(request["cursor_theme"]) not in available_cursor_themes():
        raise SDDMSettingsError("The selected cursor theme is not installed.")
    if request["background"] and not theme.supports_background:
        raise SDDMSettingsError("This theme does not declare a background setting; its files were left untouched.")
    return _run_privileged("apply", request)


def restore_defaults() -> str:
    return _run_privileged("restore")

def set_current_wallpaper() -> str:
    """Select Ouroboros Glass and snapshot the currently active wallpaper for the boot greeter."""
    scripts_root = Path(__file__).resolve().parents[1]
    if str(scripts_root) not in sys.path:
        sys.path.insert(0, str(scripts_root))
    try:
        from wallpaper import engine
    except ImportError as exc:
        raise SDDMSettingsError("The bundled Wallpaper engine is unavailable.") from exc
    preferences = engine.load_preferences()
    current = preferences.get("current")
    if not isinstance(current, str) or not current:
        raise SDDMSettingsError("No active desktop wallpaper is selected.")
    image = Path(current)
    if image.is_symlink() or not image.is_absolute() or not image.is_file():
        raise SDDMSettingsError("The current desktop wallpaper is missing or unsafe.")
    theme = next((item for item in list_themes() if item.name == "ouroboros-glass"), None)
    if theme is None or not theme.supports_background:
        raise SDDMSettingsError("Ouroboros Glass is not installed or does not declare a background setting.")
    return apply_settings({
        "theme": theme.name,
        "font": "",
        "cursor_theme": "",
        "cursor_size": 24,
        "background": str(image),
    })


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ouroboros SDDM Settings helper")
    parser.add_argument(
        "--use-current-wallpaper",
        action="store_true",
        help="authorize and snapshot the current desktop wallpaper for Ouroboros Glass",
    )
    args = parser.parse_args(argv)
    if not args.use_current_wallpaper:
        parser.error("choose --use-current-wallpaper")
    try:
        print(set_current_wallpaper())
    except (SDDMSettingsError, OSError, ValueError) as exc:
        print(f"SDDM wallpaper setup failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
