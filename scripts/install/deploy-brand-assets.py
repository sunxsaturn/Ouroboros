#!/usr/bin/env python3
"""Deploy the complete Ouroboros Arcana icon and sword cursor themes."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from typing import Callable, Sequence

PROJECT_SCRIPTS = Path(__file__).resolve().parents[1]
if str(PROJECT_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(PROJECT_SCRIPTS))
import brand_palette  # noqa: E402
import brand_icons  # noqa: E402

ICON_THEME = "Ouroboros-Arcana"
CURSOR_THEME = "Ouroboros-Cursor"
CURSOR_SIZE = 30
ICON_FILES = (
    "firefox.svg", "easyeffects.svg", "qpwgraph.svg", "guitarix.svg", "calf.svg",
    "steam.svg", "prismlauncher.svg", "org.prismlauncher.PrismLauncher.svg",
    "heroic.svg", "com.heroicgameslauncher.hgl.svg",
    "discord.svg", "com.discordapp.Discord.svg",
    "spotify.svg", "spotify-launcher.svg", "com.spotify.Client.svg",
    "whatsie.svg", "com.ktechpit.whatsie.svg", "reaper.svg", "hyprshot.svg",
    "thunar.svg", "org.xfce.thunar.svg", "utilities-terminal.svg", "fuzzel.svg",
    "ouroboros-settings.svg", "org.archhyprland.Settings.svg",
    "ouroboros-power.svg", "org.archhyprland.PowerMenu.svg",
    "ouroboros-wallpaper.svg", "org.archhyprland.Wallpaper.svg",
    "ouroboros-image-viewer.svg", "org.ouroboros.ImageViewer.svg",
    "ouroboros-control-center.svg", "org.archhyprland.ControlCenter.svg",
    "ouroboros-crest.svg", "preferences-system.svg", "system-shutdown.svg",
    "preferences-desktop-wallpaper.svg", "image-x-generic.svg",
    "kitty.svg", "calf-plugins.svg", "com.github.wwmm.easyeffects.svg",
    "org.rncbc.qpwgraph.svg", "spotify-client.svg",
)
CURSOR_SOURCES = (
    "pointer", "selection_sword", "text", "busy", "crosshair", "move",
    "grab", "grabbed", "resize_ew", "resize_ns", "resize_diag", "resize_anti", "forbidden",
)
# XCursor shape name -> (source image, hotspot x, hotspot y).
XCURSOR_MAP = {
    "left_ptr": ("pointer", 5, 3), "default": ("pointer", 5, 3), "arrow": ("pointer", 5, 3),
    "hand2": ("selection_sword", 32, 3), "pointer": ("selection_sword", 32, 3), "pointing_hand": ("selection_sword", 32, 3),
    "text": ("text", 31, 31), "xterm": ("text", 31, 31), "ibeam": ("text", 31, 31),
    "wait": ("busy", 32, 32), "watch": ("busy", 32, 32), "progress": ("busy", 32, 32),
    "crosshair": ("crosshair", 32, 32),
    "move": ("move", 32, 32), "fleur": ("move", 32, 32), "size_all": ("move", 32, 32),
    "grab": ("grab", 7, 7), "openhand": ("grab", 7, 7),
    "grabbing": ("grabbed", 8, 5), "closedhand": ("grabbed", 8, 5),
    "ew-resize": ("resize_ew", 32, 32), "size_hor": ("resize_ew", 32, 32), "col-resize": ("resize_ew", 32, 32),
    "ns-resize": ("resize_ns", 32, 32), "size_ver": ("resize_ns", 32, 32), "row-resize": ("resize_ns", 32, 32),
    "nwse-resize": ("resize_diag", 32, 32), "nesw-resize": ("resize_anti", 32, 32),
    "size_fdiag": ("resize_diag", 32, 32), "size_bdiag": ("resize_anti", 32, 32),
    "not-allowed": ("forbidden", 32, 32), "no-drop": ("forbidden", 32, 32),
    "right_ptr": ("pointer", 5, 3), "top_left_arrow": ("pointer", 5, 3),
    "left_ptr_watch": ("busy", 7, 4),
    "hand1": ("selection_sword", 32, 3), "help": ("selection_sword", 32, 3), "context-menu": ("selection_sword", 32, 3),
    "copy": ("selection_sword", 32, 3), "alias": ("selection_sword", 32, 3), "dnd-copy": ("selection_sword", 32, 3),
    "dnd-link": ("selection_sword", 32, 3), "dnd-ask": ("selection_sword", 32, 3),
    "dnd-move": ("move", 32, 32), "all-scroll": ("move", 32, 32),
    "cross": ("crosshair", 32, 32), "cell": ("crosshair", 32, 32),
    "circle": ("crosshair", 32, 32), "target": ("crosshair", 32, 32),
    "vertical-text": ("text", 31, 31), "zoom-in": ("crosshair", 32, 32),
    "zoom-out": ("crosshair", 32, 32),
    "n-resize": ("resize_ns", 32, 32), "s-resize": ("resize_ns", 32, 32),
    "top_side": ("resize_ns", 32, 32), "bottom_side": ("resize_ns", 32, 32),
    "e-resize": ("resize_ew", 32, 32), "w-resize": ("resize_ew", 32, 32),
    "left_side": ("resize_ew", 32, 32), "right_side": ("resize_ew", 32, 32),
    "ne-resize": ("resize_anti", 32, 32), "sw-resize": ("resize_anti", 32, 32),
    "top_right_corner": ("resize_anti", 32, 32), "bottom_left_corner": ("resize_anti", 32, 32),
    "nw-resize": ("resize_diag", 32, 32), "se-resize": ("resize_diag", 32, 32),
    "top_left_corner": ("resize_diag", 32, 32), "bottom_right_corner": ("resize_diag", 32, 32),
}
# Hyprcursor shape directory -> (source, overridden names, normalized hotspot).
HYPRCURSOR_MAP = {
    "left_ptr": ("pointer", ("default", "arrow", "left_ptr", "right_ptr", "top_left_arrow"), (0.0781, 0.0469)),
    "hand": ("selection_sword", ("pointer", "hand2", "hand1", "pointing_hand", "help", "context-menu", "copy", "alias", "dnd-copy", "dnd-link", "dnd-ask"), (0.5000, 0.0469)),
    "text": ("text", ("text", "xterm", "ibeam", "vertical-text"), (0.5, 0.5)),
    "wait": ("busy", ("wait", "watch", "left_ptr_watch"), (0.5, 0.5)),
    "progress": ("busy", ("progress",), (0.5, 0.5)),
    "crosshair": ("crosshair", ("crosshair", "cross", "cell", "circle", "target", "zoom-in", "zoom-out"), (0.5, 0.5)),
    "move": ("move", ("move", "fleur", "size_all", "all-scroll", "dnd-move"), (0.5, 0.5)),
    "grab": ("grab", ("grab", "openhand"), (0.1094, 0.1094)),
    "grabbing": ("grabbed", ("grabbing", "closedhand"), (0.1250, 0.0781)),
    "ew-resize": ("resize_ew", ("ew-resize", "size_hor", "col-resize", "e-resize", "w-resize", "left_side", "right_side"), (0.5, 0.5)),
    "ns-resize": ("resize_ns", ("ns-resize", "size_ver", "row-resize", "n-resize", "s-resize", "top_side", "bottom_side"), (0.5, 0.5)),
    "nwse-resize": ("resize_diag", ("nwse-resize", "size_fdiag", "nw-resize", "se-resize", "top_left_corner", "bottom_right_corner"), (0.5, 0.5)),
    "nesw-resize": ("resize_anti", ("nesw-resize", "size_bdiag", "ne-resize", "sw-resize", "top_right_corner", "bottom_left_corner"), (0.5, 0.5)),
    "not-allowed": ("forbidden", ("not-allowed", "no-drop"), (0.5, 0.5)),
}
SOURCE_FILES = (
    "scripts/brand_palette.py",
    "scripts/brand_icons.py",
    "brand/crest.svg",
    "brand/icons/index.theme",
    "brand/icons/scalable/apps/firefox.svg",
    "brand/icons/scalable/apps/easyeffects.svg",
    "brand/icons/scalable/apps/qpwgraph.svg",
    "brand/icons/scalable/apps/guitarix.svg",
    "brand/icons/scalable/apps/calf.svg",
    "brand/icons/scalable/apps/steam.svg",
    "brand/icons/scalable/apps/prismlauncher.svg",
    "brand/icons/scalable/apps/org.prismlauncher.PrismLauncher.svg",
    "brand/icons/scalable/apps/heroic.svg",
    "brand/icons/scalable/apps/com.heroicgameslauncher.hgl.svg",
    "brand/icons/scalable/apps/discord.svg",
    "brand/icons/scalable/apps/com.discordapp.Discord.svg",
    "brand/icons/scalable/apps/spotify.svg",
    "brand/icons/scalable/apps/spotify-launcher.svg",
    "brand/icons/scalable/apps/com.spotify.Client.svg",
    "brand/icons/scalable/apps/whatsie.svg",
    "brand/icons/scalable/apps/com.ktechpit.whatsie.svg",
    "brand/icons/scalable/apps/reaper.svg",
    "brand/icons/scalable/apps/hyprshot.svg",
    "brand/icons/scalable/apps/thunar.svg",
    "brand/icons/scalable/apps/org.xfce.thunar.svg",
    "brand/icons/scalable/apps/utilities-terminal.svg",
    "brand/icons/scalable/apps/fuzzel.svg",
    "brand/icons/scalable/apps/ouroboros-settings.svg",
    "brand/icons/scalable/apps/org.archhyprland.Settings.svg",
    "brand/icons/scalable/apps/ouroboros-power.svg",
    "brand/icons/scalable/apps/org.archhyprland.PowerMenu.svg",
    "brand/icons/scalable/apps/ouroboros-wallpaper.svg",
    "brand/icons/scalable/apps/org.archhyprland.Wallpaper.svg",
    "brand/icons/scalable/apps/ouroboros-image-viewer.svg",
    "brand/icons/scalable/apps/org.ouroboros.ImageViewer.svg",
    "brand/icons/scalable/apps/ouroboros-control-center.svg",
    "brand/icons/scalable/apps/org.archhyprland.ControlCenter.svg",
    "brand/icons/scalable/apps/ouroboros-crest.svg",
    "brand/icons/scalable/apps/preferences-system.svg",
    "brand/icons/scalable/apps/system-shutdown.svg",
    "brand/icons/scalable/apps/preferences-desktop-wallpaper.svg",
    "brand/icons/scalable/apps/image-x-generic.svg",
    "brand/icons/scalable/apps/kitty.svg",
    "brand/icons/scalable/apps/calf-plugins.svg",
    "brand/icons/scalable/apps/com.github.wwmm.easyeffects.svg",
    "brand/icons/scalable/apps/org.rncbc.qpwgraph.svg",
    "brand/icons/scalable/apps/spotify-client.svg",
    "brand/cursors/index.theme",
    "brand/cursors/manifest.hl",
    "brand/cursors/source/pointer.svg",
    "brand/cursors/source/selection_sword.svg",
    "brand/cursors/source/text.svg",
    "brand/cursors/source/busy.svg",
    "brand/cursors/source/crosshair.svg",
    "brand/cursors/source/move.svg",
    "brand/cursors/source/grab.svg",
    "brand/cursors/source/grabbed.svg",
    "brand/cursors/source/resize_ew.svg",
    "brand/cursors/source/resize_ns.svg",
    "brand/cursors/source/resize_diag.svg",
    "brand/cursors/source/resize_anti.svg",
    "brand/cursors/source/forbidden.svg",
)

Runner = Callable[..., subprocess.CompletedProcess[str]]


class DeploymentError(RuntimeError):
    """A theme asset or user configuration could not be safely deployed."""


def _home() -> Path:
    try:
        return Path.home().resolve(strict=True)
    except OSError as exc:
        raise DeploymentError("The desktop user's home directory is unavailable.") from exc


def _safe_path(path: Path, home: Path) -> Path:
    absolute = Path(os.path.abspath(os.fspath(path)))
    if absolute == home or home not in absolute.parents:
        raise DeploymentError("A theme path must remain inside the desktop user's home.")
    current = home
    for component in absolute.relative_to(home).parts:
        current = current / component
        if current.is_symlink():
            raise DeploymentError(f"Refusing a symlink in a theme path: {current}")
        if current.exists() and current != absolute and not current.is_dir():
            raise DeploymentError(f"A theme path component is not a directory: {current}")
    if absolute.resolve(strict=False) == home or home not in absolute.resolve(strict=False).parents:
        raise DeploymentError("A theme path resolves outside the desktop user's home.")
    return absolute


def _source_bytes(root: Path, relative: str) -> bytes:
    path = root / relative
    try:
        info = path.lstat()
        if path.is_symlink() or not path.is_file() or info.st_size <= 0:
            raise DeploymentError(f"A theme source is not a non-empty regular file: {relative}")
        data = path.read_bytes()
    except OSError as exc:
        raise DeploymentError(f"A required theme source is unavailable: {relative}") from exc
    if b"\0" in data:
        raise DeploymentError(f"A theme source contains binary data: {relative}")
    try:
        data.decode("utf-8")
    except UnicodeError as exc:
        raise DeploymentError(f"A theme source is not valid UTF-8: {relative}") from exc
    return data


def _run(argv: Sequence[str], *, runner: Runner = subprocess.run, timeout: float = 12.0) -> str:
    try:
        result = runner(
            list(argv), stdin=subprocess.DEVNULL, capture_output=True, text=True,
            timeout=timeout, check=False, shell=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise DeploymentError(f"Could not run {argv[0]}: {exc}") from exc
    if result.returncode != 0:
        detail = " ".join((result.stderr or result.stdout or "command failed").split())[:240]
        raise DeploymentError(f"{argv[0]} failed: {detail}")
    return result.stdout


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _replace_tree(staging: Path, target: Path) -> Path | None:
    backup = None
    if target.exists() or target.is_symlink():
        if target.is_symlink() or not target.is_dir():
            raise DeploymentError(f"Refusing to replace a non-directory theme target: {target}")
        backup = target.with_name(f"{target.name}.backup.{_stamp()}")
        suffix = 0
        while backup.exists() or backup.is_symlink():
            suffix += 1
            backup = target.with_name(f"{target.name}.backup.{_stamp()}.{suffix}")
        os.replace(target, backup)
    try:
        os.replace(staging, target)
    except OSError:
        if backup is not None and backup.exists() and not target.exists():
            os.replace(backup, target)
        raise
    return backup


def _build_icon_theme(root: Path, stage: Path) -> None:
    active_root = stage / "scalable"
    templates_root = stage / "templates" / "scalable"
    active_root.mkdir(parents=True, mode=0o755)
    templates_root.mkdir(parents=True, mode=0o755)
    (stage / "index.theme").write_bytes(_source_bytes(root, "brand/icons/index.theme"))

    # Hand-authored application icons remain source SVGs in the repository.
    # Store immutable originals for deterministic accent updates.
    for name in ICON_FILES:
        relative = Path("apps") / name
        source = _source_bytes(root, f"brand/icons/scalable/{relative.as_posix()}")
        template = templates_root / relative
        active = active_root / relative
        template.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
        active.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
        template.write_bytes(source)
        active.write_bytes(
            brand_palette.recolor_svg(
                source,
                {"schema": 1, "accent": "#b51e3a", "fallback_used": False},
            )
        )

    # Fill the Freedesktop icon contexts with consistent original vector glyphs.
    # The source module is deterministic and generates assets locally at install
    # time, so the streamed installer only needs to fetch one canonical source.
    for context, name, title, symbol in brand_icons.iter_assets():
        relative = Path(context) / name
        source = brand_icons.render_svg(title, symbol)
        template = templates_root / relative
        active = active_root / relative
        template.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
        active.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
        template.write_bytes(source)
        active.write_bytes(
            brand_palette.recolor_svg(
                source,
                {"schema": 1, "accent": "#b51e3a", "fallback_used": False},
            )
        )

    # Add a themed glyph for every installed desktop entry not already covered
    # by a hand-authored app icon or the curated common-app alias inventory.
    for filename, title in brand_icons.iter_installed_application_icons():
        relative = Path("apps") / filename
        template = templates_root / relative
        active = active_root / relative
        template.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
        active.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
        source = brand_icons.render_application_fallback(title, Path(filename).stem)
        template.write_bytes(source)
        active.write_bytes(
            brand_palette.recolor_svg(
                source,
                {"schema": 1, "accent": "#b51e3a", "fallback_used": False},
            )
        )


def _build_cursor_theme(root: Path, stage: Path, *, runner: Runner = subprocess.run) -> None:
    """Build native Hyprcursor SVGs and legacy XCursor binaries from the same originals."""
    (stage / "cursors").mkdir(parents=True, mode=0o755)
    (stage / "hyprcursors").mkdir(parents=True, mode=0o755)
    (stage / "index.theme").write_bytes(_source_bytes(root, "brand/cursors/index.theme"))
    (stage / "manifest.hl").write_bytes(_source_bytes(root, "brand/cursors/manifest.hl"))
    source_images = {
        name: brand_palette.recolor_svg(
            _source_bytes(root, f"brand/cursors/source/{name}.svg"),
            {"schema": 1, "accent": "#b51e3a", "fallback_used": False},
        )
        for name in CURSOR_SOURCES
    }

    # Render each source at the configured XCursor size and its 2x variant.
    # The generator consumes ordinary PNGs and the standard text manifest.
    with tempfile.TemporaryDirectory(prefix="ouroboros-cursor-build-") as temporary:
        temp = Path(temporary)
        png_paths: dict[tuple[str, int], Path] = {}
        for name, data in source_images.items():
            svg_path = temp / f"{name}.svg"
            svg_path.write_bytes(data)
            for size in (CURSOR_SIZE, CURSOR_SIZE * 2):
                png_path = temp / f"{name}-{size}.png"
                _run(
                    [
                        "rsvg-convert",
                        f"--width={size}",
                        f"--height={size}",
                        f"--output={png_path}",
                        str(svg_path),
                    ],
                    runner=runner,
                )
                if not png_path.is_file() or png_path.stat().st_size <= 0:
                    raise DeploymentError(f"Could not render the {name} cursor at {size}px.")
                png_paths[(name, size)] = png_path

        for cursor_name, (source_name, hotspot_x, hotspot_y) in XCURSOR_MAP.items():
            config = temp / f"{cursor_name}.conf"
            entries = []
            for size in (CURSOR_SIZE, CURSOR_SIZE * 2):
                xhot = round(hotspot_x * size / 64)
                yhot = round(hotspot_y * size / 64)
                if not (0 <= xhot < size and 0 <= yhot < size):
                    raise DeploymentError(f"The {cursor_name} cursor hotspot is outside its image.")
                entries.append(f"{size} {xhot} {yhot} {png_paths[(source_name, size)]}")
            config.write_text("\n".join(entries) + "\n", encoding="utf-8")
            _run(
                ["xcursorgen", str(config), str(stage / "cursors" / cursor_name)],
                runner=runner,
            )
            if not (stage / "cursors" / cursor_name).is_file():
                raise DeploymentError(f"Could not generate the {cursor_name} XCursor.")

    for cursor_name, (source_name, aliases, hotspot) in HYPRCURSOR_MAP.items():
        directory = stage / "hyprcursors" / cursor_name
        directory.mkdir(parents=True, mode=0o755)
        (directory / "image.svg").write_bytes(source_images[source_name])
        overrides = "\n".join(f"define_override = {name}" for name in aliases)
        meta = (
            "resize_algorithm = bilinear\n"
            f"hotspot_x = {hotspot[0]:.4f}\n"
            f"hotspot_y = {hotspot[1]:.4f}\n"
            f"{overrides}\n"
            "define_size = 64, image.svg\n"
        )
        (directory / "meta.hl").write_text(meta, encoding="utf-8")


def _merge_ini_setting(existing: bytes | None, section: str, key: str, value: str) -> bytes:
    try:
        lines = existing.decode("utf-8").splitlines() if existing is not None else []
    except UnicodeError as exc:
        raise DeploymentError("An existing GTK/Qt preferences file is not valid UTF-8.") from exc
    section_start = next((i for i, line in enumerate(lines) if line.strip().casefold() == f"[{section}]".casefold()), None)
    if section_start is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines.extend((f"[{section}]", f"{key}={value}"))
        return ("\n".join(lines).rstrip() + "\n").encode("utf-8")
    section_end = next(
        (i for i in range(section_start + 1, len(lines))
         if lines[i].strip().startswith("[") and lines[i].strip().endswith("]")),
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


def _atomic_write(path: Path, payload: bytes, home: Path) -> Path | None:
    path = _safe_path(path, home)
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise DeploymentError(f"Refusing to replace an unsafe settings file: {path.name}")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
    backup = None
    if path.exists():
        backup = path.with_name(f"{path.name}.backup.{_stamp()}")
        suffix = 0
        while backup.exists() or backup.is_symlink():
            suffix += 1
            backup = path.with_name(f"{path.name}.backup.{_stamp()}.{suffix}")
        shutil.copy2(path, backup)
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(name, 0o600)
        os.replace(name, path)
    finally:
        try:
            os.unlink(name)
        except FileNotFoundError:
            pass
    return backup


def _configure_gsettings(runner: Runner) -> bool:
    gsettings = shutil.which("gsettings", path="/usr/bin:/bin")
    if not gsettings or not (os.environ.get("DBUS_SESSION_BUS_ADDRESS") or os.environ.get("XDG_RUNTIME_DIR")):
        return False
    try:
        keys = set(_run([gsettings, "list-keys", "org.gnome.desktop.interface"], runner=runner).split())
        for key, value in (
            ("icon-theme", ICON_THEME),
            ("cursor-theme", CURSOR_THEME),
            ("cursor-size", str(CURSOR_SIZE)),
        ):
            if key in keys:
                _run([gsettings, "set", "org.gnome.desktop.interface", key, value], runner=runner)
        return True
    except DeploymentError:
        # GTK settings.ini and the XCursor/Hyprcursor environment variables remain
        # in place as a deterministic fallback when the session bus is unavailable.
        return False


def _grant_flatpak_theme_access(icons_root: Path, legacy_icons_root: Path, runner: Runner) -> bool:
    flatpak = shutil.which("flatpak", path="/usr/bin:/bin")
    if not flatpak:
        return False
    # Flatpak uses an app-private XDG_DATA_HOME. Grant read-only access to the
    # legacy icon root, which contains only the two Ouroboros themes plus any
    # user-supplied icon assets already stored there.
    _run([
        flatpak, "override", "--user",
        f"--filesystem={legacy_icons_root}:ro",
    ], runner=runner)
    return True


def deploy(root: Path, home: Path, *, runner: Runner = subprocess.run) -> dict[str, Path]:
    if os.geteuid() == 0:
        raise DeploymentError("Run theme deployment as the normal desktop user, never as root.")
    home = home.resolve(strict=True)
    data_value = os.environ.get("XDG_DATA_HOME")
    data_home = Path(data_value) if data_value else home / ".local" / "share"
    if not data_home.is_absolute():
        raise DeploymentError("XDG_DATA_HOME must be an absolute path.")
    data_home = _safe_path(data_home, home)
    icons_root = _safe_path(data_home / "icons", home)
    legacy_icons_root = _safe_path(home / ".icons", home)
    icons_root.mkdir(parents=True, exist_ok=True, mode=0o755)
    legacy_icons_root.mkdir(parents=True, exist_ok=True, mode=0o755)

    staged: list[tuple[Path, Path]] = []
    backups: dict[str, Path] = {}
    installed_trees: list[tuple[Path, Path | None]] = []
    changed_files: list[tuple[Path, Path | None]] = []
    try:
        for name, builder in (
            (ICON_THEME, lambda stage: _build_icon_theme(root, stage)),
            (CURSOR_THEME, lambda stage: _build_cursor_theme(root, stage, runner=runner)),
        ):
            target = _safe_path(icons_root / name, home)
            stage = Path(tempfile.mkdtemp(prefix=f".{name}-", dir=icons_root))
            staged.append((stage, target))
            builder(stage)

            # Mirror the same single theme in the legacy icon search root.
            # This is required by XCursor and by Flatpak GTK applications.
            legacy_target = _safe_path(legacy_icons_root / name, home)
            legacy_stage = Path(tempfile.mkdtemp(prefix=f".{name}-", dir=legacy_icons_root))
            shutil.rmtree(legacy_stage)
            shutil.copytree(stage, legacy_stage)
            staged.append((legacy_stage, legacy_target))

        for stage, target in staged:
            backup = _replace_tree(stage, target)
            installed_trees.append((target, backup))
            if backup is not None:
                backups[target.name] = backup

        config_value = os.environ.get("XDG_CONFIG_HOME")
        config_home = Path(config_value) if config_value else home / ".config"
        if not config_home.is_absolute():
            raise DeploymentError("XDG_CONFIG_HOME must be an absolute path.")
        config_home = _safe_path(config_home, home)
        for gtk_version in ("gtk-3.0", "gtk-4.0"):
            path = _safe_path(config_home / gtk_version / "settings.ini", home)
            for key, value in (
                ("gtk-icon-theme-name", ICON_THEME),
                ("gtk-cursor-theme-name", CURSOR_THEME),
                ("gtk-cursor-theme-size", str(CURSOR_SIZE)),
            ):
                existing = path.read_bytes() if path.is_file() else None
                payload = _merge_ini_setting(existing, "Settings", key, value)
                backup = _atomic_write(path, payload, home)
                changed_files.append((path, backup))
                if backup is not None:
                    backups[f"{gtk_version}/{key}"] = backup

        for qt_version in ("qt5ct", "qt6ct"):
            path = _safe_path(config_home / qt_version / f"{qt_version}.conf", home)
            existing = path.read_bytes() if path.is_file() else None
            payload = _merge_ini_setting(existing, "Appearance", "icon_theme", ICON_THEME)
            backup = _atomic_write(path, payload, home)
            changed_files.append((path, backup))
            if backup is not None:
                backups[f"{qt_version}.conf"] = backup

        # Also set the generic XCursor default for applications that explicitly
        # request "default" rather than reading XCURSOR_THEME.
        default_cursor = (
            "[Icon Theme]\n"
            "Name=Ouroboros Default Cursor\n"
            f"Inherits={CURSOR_THEME}\n"
        ).encode("utf-8")
        for icon_root in (icons_root, legacy_icons_root):
            path = _safe_path(icon_root / "default" / "index.theme", home)
            existing = path.read_bytes() if path.is_file() else None
            backup = _atomic_write(path, default_cursor, home)
            changed_files.append((path, backup))
            if backup is not None:
                backups[f"{icon_root.name}/default/index.theme"] = backup

        crest_dir = _safe_path(data_home / "ouroboros", home)
        crest_dir.mkdir(parents=True, exist_ok=True, mode=0o755)
        crest_path = _safe_path(crest_dir / "crest.svg", home)
        crest_backup = _atomic_write(
            crest_path,
            brand_palette.recolor_svg(
                _source_bytes(root, "brand/crest.svg"),
                {"schema": 1, "accent": "#b51e3a", "fallback_used": False},
            ),
            home,
        )
        changed_files.append((crest_path, crest_backup))
        if crest_backup is not None:
            backups["crest.svg"] = crest_backup

        # If Wallpaper already has an active saved accent, apply it immediately
        # rather than waiting for the next rotation or login restoration.
        saved_palette_path = _safe_path(
            config_home / "arch-hyprland-desktop" / "wallpaper-palette.json", home
        )
        if saved_palette_path.exists() or saved_palette_path.is_symlink():
            if saved_palette_path.is_symlink() or not saved_palette_path.is_file():
                raise DeploymentError("The saved wallpaper palette is not a regular user file.")
            if saved_palette_path.stat().st_size > 64 * 1024:
                raise DeploymentError("The saved wallpaper palette exceeds its size limit.")
            try:
                saved_palette = json.loads(saved_palette_path.read_text(encoding="utf-8"))
                brand_palette.apply_wallpaper_palette(saved_palette, home=home)
            except (OSError, UnicodeError, ValueError, brand_palette.BrandPaletteError) as exc:
                raise DeploymentError(f"Could not apply the saved wallpaper accent to Arcana icons: {exc}") from exc

        flatpak_access = _grant_flatpak_theme_access(icons_root, legacy_icons_root, runner)
        _configure_gsettings(runner)
        print(f"Installed icon theme: {icons_root / ICON_THEME}")
        print(f"Installed Hyprcursor and XCursor theme: {icons_root / CURSOR_THEME}")
        print(f"Mirrored the same two themes for legacy clients: {legacy_icons_root}")
        print("Configured GTK 3/4 and Qt 5/6 icon preferences.")
        print(f"Installed the master heraldic crest: {crest_path}")
        print("Flatpak themes are exposed read-only." if flatpak_access else "Flatpak was unavailable; no sandbox override was needed.")
        for name, backup in backups.items():
            print(f"Preserved previous {name}: {backup}")
        return {"icons": icons_root / ICON_THEME, "cursor": icons_root / CURSOR_THEME}
    except Exception:
        # Restore changed user config files and both previous theme directories.
        for path, backup in reversed(changed_files):
            try:
                if backup is not None and backup.exists():
                    os.replace(backup, path)
                elif path.exists() and path.is_file():
                    path.unlink()
            except OSError:
                pass
        for target, backup in reversed(installed_trees):
            try:
                if target.exists() and target.is_dir() and not target.is_symlink():
                    shutil.rmtree(target)
                if backup is not None and backup.exists():
                    os.replace(backup, target)
            except OSError:
                pass
        for stage, _target in staged:
            if stage.exists():
                shutil.rmtree(stage, ignore_errors=True)
        raise


def main() -> int:
    args = sys.argv[1:]
    if args not in ([], ["--dry-run"]):
        print("Usage: deploy-brand-assets.py [--dry-run]", file=sys.stderr)
        return 2
    try:
        if os.geteuid() == 0:
            raise DeploymentError("Run theme deployment as the normal desktop user.")
        root = Path(__file__).resolve().parents[2]
        for relative in SOURCE_FILES:
            _source_bytes(root, relative)
        home = _home()
        data_value = os.environ.get("XDG_DATA_HOME")
        data_home = Path(data_value) if data_value else home / ".local" / "share"
        if not data_home.is_absolute():
            raise DeploymentError("XDG_DATA_HOME must be an absolute path.")
        icons_root = _safe_path(data_home / "icons", home)
        if "--dry-run" in args:
            print("PLAN ONLY — install the complete Ouroboros Arcana application/file/device icon family and sword-only cursor theme.")
            print(f"Icon destination: {icons_root / ICON_THEME}")
            print(f"Cursor destination: {icons_root / CURSOR_THEME}")
            print("GTK 3/4, Qt 5/6, Hyprcursor, XCursor and Flatpak integration will be configured.")
            print("No files, settings, services or application permissions were changed.")
            return 0
        deploy(root, home)
        return 0
    except (OSError, DeploymentError, UnicodeError) as exc:
        print(f"Ouroboros brand asset deployment failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
