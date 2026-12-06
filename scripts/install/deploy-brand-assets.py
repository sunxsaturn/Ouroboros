#!/usr/bin/env python3
"""Deploy the complete Ouroboros Arcana icon and selectable cursor themes."""
from __future__ import annotations

import configparser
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
import brand_cursor  # noqa: E402

CURSOR_SOURCES = brand_cursor.CURSOR_SOURCES
XCURSOR_MAP = brand_cursor.XCURSOR_MAP
HYPRCURSOR_MAP = brand_cursor.HYPRCURSOR_MAP

ICON_THEME = "Ouroboros-Arcana"
CURSOR_THEME = "Ouroboros-Cursor"
GTK_THEME = "Ouroboros-Obsidian"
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
SOURCE_FILES = (
    "scripts/brand_palette.py",
    "scripts/brand_cursor.py",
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
    "brand/cursors/source/pointer_broadsword.svg",
    "brand/cursors/source/pointer_scepter.svg",
    "brand/cursors/source/pointer_quill.svg",
    "brand/cursors/source/pointer_grimoire.svg",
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

    # Curated application marks retain their original central artwork, but the
    # old shared starburst background is replaced by the medieval sword shield.
    # The decorated SVG becomes the immutable wallpaper-recoloring template.
    for name in ICON_FILES:
        relative = Path("apps") / name
        original = _source_bytes(root, f"brand/icons/scalable/{relative.as_posix()}")
        title = Path(name).stem.replace(".", " ").replace("-", " ").replace("_", " ").title()
        source = brand_icons.decorate_existing_svg(title, original)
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

    # Validate the theme index and every declared context before publishing.
    try:
        parser = configparser.ConfigParser(interpolation=None)
        parser.read_string((stage / "index.theme").read_text(encoding="utf-8"))
        directories = [
            item.strip()
            for item in parser["Icon Theme"]["Directories"].split(";")
            if item.strip()
        ]
    except (OSError, UnicodeError, configparser.Error, KeyError) as exc:
        raise DeploymentError("The Arcana icon theme index is invalid.") from exc
    if not directories:
        raise DeploymentError("The Arcana icon theme declares no icon directories.")
    for directory in directories:
        path = stage / directory
        if path.is_symlink() or not path.is_dir() or not any(path.glob("*.svg")):
            raise DeploymentError(f"The Arcana icon theme context is incomplete: {directory}")


def _build_cursor_theme(
    root: Path,
    stage: Path,
    *,
    pointer_style: str = brand_cursor.DEFAULT_POINTER_STYLE,
    runner: Runner = subprocess.run,
) -> None:
    """Build Hyprcursor and XCursor outputs while retaining immutable SVG sources."""
    brand_cursor.build_cursor_theme(
        root / "brand" / "cursors",
        stage,
        {"schema": 1, "accent": "#b51e3a", "fallback_used": False},
        pointer_style=pointer_style,
        runner=runner,
    )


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


def _grant_flatpak_theme_access(
    icons_root: Path,
    legacy_icons_root: Path,
    runner: Runner,
    gtk_theme_root: Path | None = None,
) -> bool:
    flatpak = shutil.which("flatpak", path="/usr/bin:/bin")
    if not flatpak:
        return False
    # Flatpak uses an app-private XDG_DATA_HOME. Expose only the managed legacy
    # icon tree and this one GTK theme, both read-only; never grant ~/.themes.
    command = [
        flatpak, "override", "--user",
        f"--filesystem={legacy_icons_root}:ro",
    ]
    if gtk_theme_root is not None:
        if gtk_theme_root.is_symlink() or not gtk_theme_root.is_dir():
            raise DeploymentError("The Obsidian GTK theme path is unsafe; no Flatpak override was applied.")
        command.append(f"--filesystem={gtk_theme_root}:ro")
    _run(command, runner=runner)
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
        pointer_style = brand_cursor.load_pointer_style(home)
        for name, builder in (
            (ICON_THEME, lambda stage: _build_icon_theme(root, stage)),
            (CURSOR_THEME, lambda stage: _build_cursor_theme(
                root, stage, pointer_style=pointer_style, runner=runner
            )),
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
        crest_templates = _safe_path(crest_dir / "templates", home)
        crest_templates.mkdir(parents=True, exist_ok=True, mode=0o755)
        crest_template = _safe_path(crest_templates / "crest.svg", home)
        crest_template_backup = _atomic_write(
            crest_template, _source_bytes(root, "brand/crest.svg"), home
        )
        changed_files.append((crest_template, crest_template_backup))
        if crest_template_backup is not None:
            backups["crest-template.svg"] = crest_template_backup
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
                brand_cursor.apply_wallpaper_palette(saved_palette, home=home, runner=runner)
            except (
                OSError,
                UnicodeError,
                ValueError,
                brand_palette.BrandPaletteError,
                brand_cursor.CursorPaletteError,
            ) as exc:
                raise DeploymentError(
                    f"Could not apply the saved wallpaper accent to Arcana assets: {exc}"
                ) from exc

        gtk_theme_root = _safe_path(home / ".themes" / GTK_THEME, home)
        if gtk_theme_root.exists() and (gtk_theme_root.is_symlink() or not gtk_theme_root.is_dir()):
            raise DeploymentError("The installed Obsidian GTK theme path is unsafe.")
        flatpak_access = _grant_flatpak_theme_access(
            icons_root, legacy_icons_root, runner,
            gtk_theme_root if gtk_theme_root.is_dir() else None,
        )
        _configure_gsettings(runner)
        try:
            from settings import appearance as appearance_settings
            appearance_settings.reconcile_managed_gtk_settings()
        except Exception as exc:
            raise DeploymentError(
                f"Could not reconcile managed GTK settings after icon/cursor deployment: {exc}"
            ) from exc
        brand_palette.sync_sddm_crest(crest_path)
        brand_cursor.sync_sddm_xcursor(icons_root / CURSOR_THEME)
        # Refresh both XDG icon roots immediately after replacing the theme.
        # If the cache utility is unavailable, GTK can still scan the SVG tree;
        # if an old cache is stale it is removed by the cache helper.
        for theme_root in (icons_root / ICON_THEME, legacy_icons_root / ICON_THEME):
            refreshed = brand_palette.refresh_icon_cache(theme_root)
            if not refreshed:
                print(f"WARNING: no GTK icon cache was generated for {theme_root}; uncached SVG lookup remains enabled.")
        # A live Hyprland session otherwise keeps its previous pointer until
        # the next login. Refresh only the compositor cursor manager, not the
        # full Hyprland configuration.
        if brand_cursor._has_live_cursor_manager():
            if not brand_cursor._refresh_cursor_manager(runner):
                raise DeploymentError("Hyprland did not accept the newly installed Ouroboros cursor theme.")
        print(f"Installed icon theme: {icons_root / ICON_THEME}")
        print(f"Installed Hyprcursor and XCursor theme: {icons_root / CURSOR_THEME}")
        print(f"Mirrored the same two themes for legacy clients: {legacy_icons_root}")
        print("Configured GTK 3/4 and Qt 5/6 icon preferences; retained the active Obsidian widget theme.")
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
            print("PLAN ONLY — install the complete Ouroboros Arcana application/file/device icon family and selectable medieval cursor theme.")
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
