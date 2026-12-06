#!/usr/bin/env python3
"""Apply an explicitly selected accent to the complete Ouroboros SVG icon theme.

The original SVGs are retained as immutable templates across all icon contexts. Only saturated artwork
colors are hue-shifted; black fields, silver linework and neutral highlights
remain untouched.
"""
from __future__ import annotations

import colorsys
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import xml.etree.ElementTree as ET

ICON_THEME = "Ouroboros-Arcana"
COLOR_TOKEN = re.compile(r"#[0-9a-fA-F]{6}(?![0-9a-fA-F])")
MAX_SVG_BYTES = 1024 * 1024


class BrandPaletteError(RuntimeError):
    """The wallpaper accent could not be safely applied to the icon theme."""


def _hex_rgb(value: object) -> tuple[int, int, int]:
    if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise BrandPaletteError("The wallpaper accent is not a valid six-digit RGB color.")
    return tuple(int(value[index:index + 2], 16) for index in (1, 3, 5))


def _safe_user_path(path: Path, home: Path) -> Path:
    absolute = Path(os.path.abspath(os.fspath(path)))
    if absolute == home or home not in absolute.parents:
        raise BrandPaletteError("An icon-theme path resolves outside the user's home.")
    current = home
    for part in absolute.relative_to(home).parts:
        current = current / part
        if current.is_symlink():
            raise BrandPaletteError(f"Refusing a symlink in the icon-theme path: {current}")
        if current.exists() and current != absolute and not current.is_dir():
            raise BrandPaletteError(f"An icon-theme path component is not a directory: {current}")
    resolved = absolute.resolve(strict=False)
    if resolved == home or home not in resolved.parents:
        raise BrandPaletteError("An icon-theme path resolves outside the user's home.")
    return absolute


def _palette_target(palette: object) -> tuple[float, float, float]:
    if not isinstance(palette, dict) or palette.get("schema") != 1:
        raise BrandPaletteError("The wallpaper palette uses an unsupported format.")
    rgb = _hex_rgb(palette.get("accent"))
    hue, saturation, value = colorsys.rgb_to_hsv(*(channel / 255 for channel in rgb))
    fallback = palette.get("fallback_used", False)
    if not isinstance(fallback, bool):
        raise BrandPaletteError("The wallpaper palette fallback flag is invalid.")
    # A neutral wallpaper produces restrained silver accents, not an arbitrary
    # fallback hue. Chromatic wallpapers supply their own hue and saturation.
    # Avoid the warm yellow/orange/brown band for every shared Arcana asset.
    # A warm wallpaper therefore yields a restrained silver accent instead of
    # painting the desktop in hues that the owner has explicitly ruled out.
    degrees = hue * 360
    if fallback or saturation < 0.22 or (saturation >= 0.22 and 15 <= degrees < 75):
        saturation = 0.08
    return hue, max(0.0, min(0.95, saturation)), max(0.22, min(0.96, value))


def _relative_luminance(rgb: tuple[int, int, int]) -> float:
    channels = []
    for channel in rgb:
        value = channel / 255
        channels.append(value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def _contrast_ratio(first: tuple[int, int, int], second: tuple[int, int, int]) -> float:
    high, low = sorted((_relative_luminance(first), _relative_luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def _palette_surface(palette: object) -> tuple[str, tuple[int, int, int]]:
    """Return the active surface mode and a validated icon contrast background."""
    mode = palette.get("mode", "dark") if isinstance(palette, dict) else "dark"
    if mode not in {"dark", "light"}:
        mode = "dark"
    if isinstance(palette, dict):
        surface = palette.get("surface_tint")
        if isinstance(surface, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", surface):
            return mode, _hex_rgb(surface)
        accent = palette.get("accent")
        if isinstance(accent, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", accent):
            background = (12, 12, 12) if mode == "dark" else (246, 246, 246)
            foreground = _hex_rgb(accent)
            mixed = tuple(round(left * 0.86 + right * 0.14) for left, right in zip(background, foreground))
            return mode, mixed
    return mode, (12, 12, 12) if mode == "dark" else (246, 246, 246)


def _contrast_safe_color(
    hue: float,
    saturation: float,
    value: float,
    background: tuple[int, int, int],
    mode: str,
) -> tuple[int, int, int]:
    """Keep the wallpaper hue but enforce 3:1 non-text contrast for icon artwork."""
    def render(level: float) -> tuple[int, int, int]:
        rgb = colorsys.hsv_to_rgb(hue, saturation, max(0.0, min(1.0, level)))
        return tuple(max(0, min(255, round(channel * 255))) for channel in rgb)

    original = render(value)
    if _contrast_ratio(original, background) >= 3.0:
        return original
    # Preserve source shading where possible; only move brightness far enough
    # to make accent details distinct against the current wallpaper surface.
    levels = (
        (value + (1.0 - value) * step / 100 for step in range(1, 101))
        if mode == "dark"
        else (value * (1.0 - step / 100) for step in range(1, 101))
    )
    for level in levels:
        candidate = render(level)
        if _contrast_ratio(candidate, background) >= 3.0:
            return candidate
    return render(1.0 if mode == "dark" else 0.0)


def recolor_svg(source: bytes, palette: object) -> bytes:
    """Retint saturated SVG colors while preserving black and silver artwork."""
    if not source or len(source) > MAX_SVG_BYTES:
        raise BrandPaletteError("An SVG icon template is empty or exceeds the size limit.")
    try:
        source_text = source.decode("utf-8")
        root = ET.fromstring(source_text)
    except (UnicodeError, ET.ParseError) as exc:
        raise BrandPaletteError("An SVG icon template is not valid UTF-8 XML.") from exc
    if not root.tag.endswith("svg"):
        raise BrandPaletteError("An icon template does not have an SVG root element.")

    target_hue, target_saturation, _target_value = _palette_target(palette)
    mode, surface = _palette_surface(palette)

    def replace(match: re.Match[str]) -> str:
        token = match.group(0)
        rgb = tuple(int(token[index:index + 2], 16) for index in (1, 3, 5))
        hue, saturation, value = colorsys.rgb_to_hsv(*(channel / 255 for channel in rgb))
        if saturation < 0.20 or value < 0.12:
            return token.lower()
        # Preserve each stop's lightness to retain metallic gradients and depth.
        # The wallpaper contributes the hue; neutral silver and black never move.
        mapped_saturation = target_saturation * (0.55 + 0.45 * min(1.0, saturation / 0.8))
        channels = _contrast_safe_color(
            target_hue, mapped_saturation, value, surface, mode
        )
        return "#{:02x}{:02x}{:02x}".format(*channels)

    output = COLOR_TOKEN.sub(replace, source_text).encode("utf-8")
    try:
        ET.fromstring(output)
    except ET.ParseError as exc:
        raise BrandPaletteError("Retinting produced invalid SVG XML.") from exc
    return output


def _atomic_write(path: Path, payload: bytes, mode: int = 0o644) -> None:
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise BrandPaletteError(f"Refusing to replace an unsafe icon file: {path.name}")
    if path.exists() and path.read_bytes() == payload:
        return
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode & 0o777)
        os.replace(temporary, path)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def _theme_roots(home: Path) -> tuple[Path, ...]:
    configured = os.environ.get("XDG_DATA_HOME")
    data_home = Path(configured) if configured else home / ".local" / "share"
    if not data_home.is_absolute():
        raise BrandPaletteError("XDG_DATA_HOME must be an absolute path.")
    roots = (
        _safe_user_path(data_home / "icons" / ICON_THEME, home),
        _safe_user_path(home / ".icons" / ICON_THEME, home),
    )
    return tuple(dict.fromkeys(roots))


def _refresh_icon_cache(theme: Path) -> bool:
    executable = shutil.which("gtk-update-icon-cache", path="/usr/bin:/bin")
    refreshed = False
    if executable:
        try:
            result = subprocess.run(
                [executable, "--force", str(theme)],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
                shell=False,
                env={"PATH": "/usr/bin:/bin"},
            )
            refreshed = result.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            refreshed = False
    if refreshed:
        return True

    # A stale binary cache can hide newly published SVG files. Remove only a
    # regular, non-symlink cache; GTK can scan the SVG hierarchy without it.
    cache = theme / ".icon-theme.cache"
    try:
        if cache.is_symlink() or (cache.exists() and not cache.is_file()):
            raise BrandPaletteError("The Arcana icon cache path is unsafe.")
        cache.unlink(missing_ok=True)
    except OSError as exc:
        raise BrandPaletteError("Could not clear a stale Arcana icon cache.") from exc
    return False


def refresh_icon_cache(theme: Path) -> bool:
    """Refresh a validated, installed Ouroboros icon theme after deployment."""
    try:
        info = theme.lstat()
    except OSError as exc:
        raise BrandPaletteError("The installed Arcana icon theme is unavailable.") from exc
    if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
        raise BrandPaletteError("Refusing to cache an unsafe icon theme directory.")
    index = theme / "index.theme"
    if index.is_symlink() or not index.is_file():
        raise BrandPaletteError("The installed Arcana icon theme has no safe index.theme.")
    return _refresh_icon_cache(theme)


def sync_sddm_crest(source: Path) -> bool:
    """Publish the validated recolored crest for the next SDDM greeter."""
    target_dir = Path("/var/lib/sddm/ouroboros")
    if not target_dir.exists() and not target_dir.is_symlink():
        return False
    temporary = None
    try:
        directory_info = target_dir.lstat()
        if not stat.S_ISDIR(directory_info.st_mode) or stat.S_ISLNK(directory_info.st_mode) or directory_info.st_uid != 0 or directory_info.st_mode & 0o002:
            raise BrandPaletteError("SDDM crest snapshot directory is not safely root-owned.")
        source_info = source.lstat()
        if not stat.S_ISREG(source_info.st_mode) or stat.S_ISLNK(source_info.st_mode) or not 0 < source_info.st_size <= MAX_SVG_BYTES:
            raise BrandPaletteError("The recolored crest is not a safe regular SVG.")
        data = source.read_bytes()
        ET.fromstring(data)
        target = target_dir / "crest.svg"
        if target.is_symlink() or (target.exists() and not target.is_file()):
            raise BrandPaletteError("The SDDM crest snapshot target is unsafe.")
        descriptor, temporary = tempfile.mkstemp(prefix=".crest.", dir=target_dir)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o644)
        os.replace(temporary, target)
        temporary = None
        return True
    except (OSError, ET.ParseError) as exc:
        raise BrandPaletteError(f"Could not publish the SDDM heraldic crest: {exc}") from exc
    finally:
        if temporary:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass


def apply_wallpaper_palette(palette: object, home: Path | None = None) -> bool:
    """Update both native and legacy copies of the icon theme atomically.

    Older installations without immutable templates are safely skipped until
    the current brand deployer has installed the template-backed theme.
    """
    try:
        current_home = (Path(home) if home is not None else Path.home()).resolve(strict=True)
    except OSError as exc:
        raise BrandPaletteError("The desktop user's home directory is unavailable.") from exc

    # Validate the palette before inspecting or modifying any installed files.
    _palette_target(palette)
    pending: list[tuple[Path, bytes, bytes | None, int]] = []
    themes: list[Path] = []
    for theme in _theme_roots(current_home):
        if not theme.exists():
            continue
        if theme.is_symlink() or not theme.is_dir():
            raise BrandPaletteError(f"Refusing an unsafe icon theme directory: {theme}")
        template_root = _safe_user_path(theme / "templates" / "scalable", current_home)
        active_root = _safe_user_path(theme / "scalable", current_home)
        # A pre-template theme is left unchanged rather than blocking wallpaper
        # rotation on an installation that has not yet received the theme update.
        if not template_root.is_dir() or not active_root.is_dir():
            continue
        source_paths = sorted(
            template_root.rglob("*.svg"),
            key=lambda item: item.relative_to(template_root).as_posix(),
        )
        for source_path in source_paths:
            _safe_user_path(source_path, current_home)
            info = source_path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_size <= 0 or info.st_size > MAX_SVG_BYTES:
                raise BrandPaletteError(f"Refusing an unsafe icon template: {source_path.name}")
            source = source_path.read_bytes()
            output = recolor_svg(source, palette)
            relative = source_path.relative_to(template_root)
            target_path = _safe_user_path(active_root / relative, current_home)
            original = None
            mode = 0o644
            if target_path.exists():
                target_info = target_path.lstat()
                if not stat.S_ISREG(target_info.st_mode) or target_info.st_size > MAX_SVG_BYTES:
                    raise BrandPaletteError(f"Refusing an unsafe or oversized installed icon: {target_path.name}")
                original = target_path.read_bytes()
                mode = stat.S_IMODE(target_info.st_mode)
            if original != output:
                pending.append((target_path, output, original, mode))
        if any(item[0].is_relative_to(active_root) for item in pending):
            themes.append(theme)

    # The master crest uses the same immutable-source strategy as the Arcana
    # icons, so wallpaper accents stay consistent in every Ouroboros surface.
    configured = os.environ.get("XDG_DATA_HOME")
    data_home = Path(configured) if configured else current_home / ".local" / "share"
    if not data_home.is_absolute():
        raise BrandPaletteError("XDG_DATA_HOME must be absolute.")
    crest_dir = _safe_user_path(data_home / "ouroboros", current_home)
    crest_template = _safe_user_path(crest_dir / "templates" / "crest.svg", current_home)
    crest_target = _safe_user_path(crest_dir / "crest.svg", current_home)
    if crest_template.is_file() and not crest_template.is_symlink():
        info = crest_template.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size <= 0 or info.st_size > MAX_SVG_BYTES:
            raise BrandPaletteError("Refusing an unsafe master crest template.")
        output = recolor_svg(crest_template.read_bytes(), palette)
        original = None
        mode = 0o644
        if crest_target.exists():
            info = crest_target.lstat()
            if not stat.S_ISREG(info.st_mode):
                raise BrandPaletteError("Refusing an unsafe installed master crest.")
            original = crest_target.read_bytes()
            mode = stat.S_IMODE(info.st_mode)
        if original != output:
            pending.append((crest_target, output, original, mode))

    if not pending:
        if crest_template.is_file():
            sync_sddm_crest(crest_target)
        return False

    written: list[tuple[Path, bytes | None, int]] = []
    try:
        for path, output, original, mode in pending:
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
            _atomic_write(path, output, mode)
            written.append((path, original, mode))
    except Exception:
        for path, original, mode in reversed(written):
            try:
                if original is None:
                    path.unlink(missing_ok=True)
                else:
                    _atomic_write(path, original, mode)
            except OSError:
                pass
        raise

    for theme in themes:
        _refresh_icon_cache(theme)
    if crest_template.is_file():
        sync_sddm_crest(crest_target)
    return True
