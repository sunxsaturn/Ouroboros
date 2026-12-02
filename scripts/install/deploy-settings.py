#!/usr/bin/env python3
"""Safely deploy user-local Waybar and Settings application files."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

SOURCE_FILES = (
    "scripts/settings/__init__.py",
    "scripts/settings/audio.py",
    "scripts/settings/appearance.py",
    "scripts/settings/navigation.py",
    "scripts/settings/notifications.py",
    "scripts/settings/updates.py",
    "scripts/settings/app.py",
    "scripts/settings/waybar.py",
    "scripts/settings/hyprland.py",
    "scripts/settings/keybindings.py",
    "scripts/wallpaper/__init__.py",
    "scripts/wallpaper/engine.py",
    "scripts/wallpaper/session.py",
    "scripts/wallpaper/app.py",
    "systemd/user/arch-hyprland-awww.service",
    "systemd/user/arch-hyprland-wallpaper.service",
    "systemd/user/arch-hyprland-wallpaper.timer",
    "config/waybar/config.jsonc",
    "config/waybar/themes/dark.css",
    "config/waybar/themes/light.css",
    "config/qt-colors/dark.conf",
    "config/qt-colors/light.conf",
    "config/fuzzel/themes/dark.ini",
    "config/fuzzel/themes/light.ini",
)
APP_ID = "org.archhyprland.Settings"
INSTALL_RELATIVE = Path(".local/lib/arch-hyprland-desktop/settings")
DESKTOP_RELATIVE = Path(".local/share/applications") / f"{APP_ID}.desktop"


class DeploymentError(RuntimeError):
    pass


def _home() -> Path:
    try:
        home = Path.home().resolve(strict=True)
    except OSError as exc:
        raise DeploymentError("The user's home directory is unavailable.") from exc
    if home == Path("/mnt/storage") or Path("/mnt/storage") in home.parents:
        raise DeploymentError("Refusing to use the protected /mnt/storage path as home.")
    return home


def _safe_path(path: Path, home: Path) -> Path:
    absolute = Path(os.path.abspath(path))
    protected = Path("/mnt/storage")
    if absolute == protected or protected in absolute.parents:
        raise DeploymentError("Refusing to access or modify the protected /mnt/storage path.")
    if absolute == home or home not in absolute.parents:
        raise DeploymentError("Refusing a settings path outside the user's home.")
    current = home
    for part in absolute.relative_to(home).parts:
        current = current / part
        if current.is_symlink():
            raise DeploymentError(f"Refusing a symlink in the settings path: {current}")
        if current.exists() and not current.is_dir() and current != absolute:
            raise DeploymentError(f"A settings path component is not a directory: {current}")
    resolved = absolute.resolve(strict=False)
    if resolved == Path("/mnt/storage") or Path("/mnt/storage") in resolved.parents:
        raise DeploymentError("Refusing to access or modify the protected /mnt/storage path.")
    if resolved == home or home not in resolved.parents:
        raise DeploymentError("Refusing a settings path outside the user's home.")
    return absolute


def _source_bytes(project_root: Path, relative: str) -> bytes:
    path = project_root / relative
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode):
            raise DeploymentError(f"A settings source is not a regular file: {relative}")
        return path.read_bytes()
    except OSError as exc:
        raise DeploymentError(f"A required settings source is unavailable: {relative}") from exc


def _atomic_write(path: Path, data: bytes, home: Path, mode: int = 0o644) -> Path | None:
    path = _safe_path(path, home)
    if path.is_symlink():
        raise DeploymentError(f"Refusing to replace a symlink: {path}")
    if path.exists() and not path.is_file():
        raise DeploymentError(f"Refusing to replace a non-file: {path}")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
    backup = None
    if path.exists():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup = path.with_name(f"{path.name}.backup.{stamp}")
        suffix = 0
        while backup.exists() or backup.is_symlink():
            suffix += 1
            backup = path.with_name(f"{path.name}.backup.{stamp}.{suffix}")
        shutil.copy2(path, backup)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
    return backup


def _desktop_quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def reload_waybar() -> None:
    """Ask Waybar to reload its user config without touching PipeWire services."""
    pgrep = shutil.which("pgrep")
    if not pgrep:
        return
    try:
        result = subprocess.run(
            [pgrep, "-x", "waybar"],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return
    if result.returncode not in (0, 1):
        return
    for value in result.stdout.splitlines():
        value = value.strip()
        if value.isdigit():
            try:
                os.kill(int(value), signal.SIGUSR2)
            except (ProcessLookupError, PermissionError):
                pass


def deploy(project_root: Path, home: Path, settings_only: bool = False) -> dict[str, Path]:
    if os.geteuid() == 0:
        raise DeploymentError("Run Settings deployment as the normal desktop user, never as root.")
    home = home.resolve(strict=True)
    config_home_value = os.environ.get("XDG_CONFIG_HOME")
    config_home = Path(config_home_value) if config_home_value else home / ".config"
    if not config_home.is_absolute():
        raise DeploymentError("XDG_CONFIG_HOME must be an absolute path.")
    config_home = _safe_path(config_home, home)

    install_root = _safe_path(home / INSTALL_RELATIVE, home)
    desktop_path = _safe_path(home / DESKTOP_RELATIVE, home)
    waybar_root = _safe_path(config_home / "waybar", home)
    directories = [install_root, desktop_path.parent]
    if not settings_only:
        directories.append(waybar_root)
    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True, mode=0o755)

    payload = {relative: _source_bytes(project_root, relative) for relative in SOURCE_FILES}
    digest = hashlib.sha256()
    for relative, data in payload.items():
        digest.update(relative.encode("utf-8") + b"\0" + data)
    version = digest.hexdigest()[:20]
    releases = _safe_path(install_root / "releases", home)
    releases.mkdir(parents=True, exist_ok=True, mode=0o755)
    release = releases / version
    _safe_path(release, home)
    if not release.exists():
        staging = Path(tempfile.mkdtemp(prefix=".settings-", dir=releases))
        try:
            for relative, data in payload.items():
                target = staging / relative
                target.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
                target.write_bytes(data)
                target.chmod(0o644)
            for directory in sorted((p for p in staging.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
                directory.chmod(0o755)
            staging.chmod(0o755)
            os.replace(staging, release)
        except Exception:
            shutil.rmtree(staging, ignore_errors=True)
            raise
    elif not release.is_dir() or release.is_symlink():
        raise DeploymentError("The versioned Settings release path is unsafe.")

    current = install_root / "current"
    if current.is_symlink():
        target = current.resolve(strict=False)
        if target.parent != releases.resolve(strict=True):
            raise DeploymentError("The existing Settings pointer targets an unexpected location.")
    elif current.exists():
        raise DeploymentError("The existing Settings pointer is not a symlink.")
    temporary_link = install_root / f".current-{os.getpid()}"
    try:
        temporary_link.symlink_to(Path("releases") / version)
        os.replace(temporary_link, current)
    finally:
        try:
            temporary_link.unlink()
        except FileNotFoundError:
            pass

    if not settings_only:
        python = shlex.quote(sys.executable)
        install_path = shlex.quote(str(current))
        waybar_config = payload["config/waybar/config.jsonc"].decode("utf-8")
        waybar_config = waybar_config.replace("@PYTHON@", python).replace("@SETTINGS_ROOT@", install_path)
        backups: dict[str, Path] = {}
        for name, data in (
            ("config.jsonc", waybar_config.encode("utf-8")),
            ("style.css", payload["config/waybar/themes/dark.css"]),
            ("style-dark.css", payload["config/waybar/themes/dark.css"]),
            ("style-light.css", payload["config/waybar/themes/light.css"]),
        ):
            backup = _atomic_write(waybar_root / name, data, home)
            if backup:
                backups[name] = backup

    app_path = current / "scripts/settings/app.py"
    desktop = (
        "[Desktop Entry]\n"
        "Version=1.0\n"
        "Type=Application\n"
        "Name=Settings\n"
        "Comment=Desktop, appearance, Waybar and audio settings\n"
        f"Exec={_desktop_quote(sys.executable)} {_desktop_quote(str(app_path))}\n"
        "Terminal=false\n"
        "StartupNotify=true\n"
        "Categories=Settings;DesktopSettings;\n"
        "Icon=preferences-system\n"
        f"StartupWMClass={APP_ID}\n"
    )
    backup = _atomic_write(desktop_path, desktop.encode("utf-8"), home)
    if backup:
        backups["desktop-entry"] = backup

    if settings_only:
        print(f"Installed Settings application bundle: {release}")
        print(f"Installed Settings application menu entry: {desktop_path}")
        print("Settings-only deployment left Waybar files, Wallpaper launcher and rotation services untouched.")
        return {"release": release, "desktop": desktop_path}

    wallpaper_app = current / "scripts/wallpaper/app.py"
    wallpaper_entry = _safe_path(home / Path(".local/share/applications/org.archhyprland.Wallpaper.desktop"), home)
    wallpaper_desktop = (
        "[Desktop Entry]\n"
        "Version=1.0\n"
        "Type=Application\n"
        "Name=Wallpapers\n"
        "Comment=Preview local images, rotate wallpapers and sync desktop accents\n"
        f"Exec={_desktop_quote(sys.executable)} {_desktop_quote(str(wallpaper_app))}\n"
        "Terminal=false\nStartupNotify=true\nCategories=Settings;DesktopSettings;\n"
        "Icon=preferences-desktop-wallpaper\nStartupWMClass=org.archhyprland.Wallpaper\n"
    )
    backup = _atomic_write(wallpaper_entry, wallpaper_desktop.encode("utf-8"), home)
    if backup:
        backups["wallpaper-desktop-entry"] = backup

    systemd_root = _safe_path(config_home / "systemd" / "user", home)
    systemd_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    for name in ("arch-hyprland-awww.service", "arch-hyprland-wallpaper.service", "arch-hyprland-wallpaper.timer"):
        unit = payload[f"systemd/user/{name}"].decode("utf-8")
        unit = unit.replace("@PYTHON@", sys.executable).replace("@WALLPAPER_ROOT@", str(current))
        backup = _atomic_write(systemd_root / name, unit.encode("utf-8"), home)
        if backup:
            backups[f"systemd-{name}"] = backup
    systemctl = shutil.which("systemctl")
    if systemctl:
        try:
            subprocess.run([systemctl, "--user", "daemon-reload"], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=5, check=False, shell=False)
        except (OSError, subprocess.TimeoutExpired):
            pass
    print(f"Installed Settings application menu entry: {desktop_path}")
    print(f"Installed Waybar configuration and theme files: {waybar_root}")
    for name, backup in backups.items():
        print(f"Preserved existing {name}: {backup}")
    reload_waybar()
    print("Audio switching uses the current PipeWire/WirePlumber session; no audio service is restarted.")
    print("Waybar was asked to reload its own configuration; PipeWire streams were not restarted.")
    print("Appearance changes are per-user; Waybar follows the XDG portal appearance preference.")
    print("Qt applications may need to be restarted after theme changes.")
    return {"release": release, "desktop": desktop_path, "waybar": waybar_root}


def main() -> int:
    args = sys.argv[1:]
    allowed = {"--dry-run", "--settings-only"}
    if len(args) != len(set(args)) or not set(args).issubset(allowed):
        print("Usage: deploy-settings.py [--dry-run] [--settings-only]", file=sys.stderr)
        return 2
    dry_run = "--dry-run" in args
    settings_only = "--settings-only" in args
    try:
        if os.geteuid() == 0:
            raise DeploymentError("Run Settings deployment as the normal desktop user.")
        root = Path(__file__).resolve().parents[2]
        for relative in SOURCE_FILES:
            _source_bytes(root, relative)
        home = _home()
        config_home_value = os.environ.get("XDG_CONFIG_HOME")
        config_home = Path(config_home_value) if config_home_value else home / ".config"
        if not config_home.is_absolute():
            raise DeploymentError("XDG_CONFIG_HOME must be an absolute path.")
        config_home = _safe_path(config_home, home)
        if dry_run:
            if settings_only:
                print("PLAN ONLY — deploy only the Settings app bundle and its desktop launcher.")
                print(f"Application bundle: {home / INSTALL_RELATIVE}")
                print(f"Settings desktop entry: {home / DESKTOP_RELATIVE}")
                print("Waybar files, Wallpaper launcher and rotation services will not be changed.")
            else:
                print("PLAN ONLY — deploy the Settings and Wallpaper apps, Waybar Studio, local rotation units and audio selector.")
                print(f"Application bundle: {home / INSTALL_RELATIVE}")
                print(f"Waybar files: {config_home / 'waybar'}")
                print(f"Desktop entry: {home / DESKTOP_RELATIVE}")
                print(f"Wallpaper entry: {home / '.local/share/applications/org.archhyprland.Wallpaper.desktop'}")
                print(f"User services: {config_home / 'systemd/user'}")
                print("Existing regular Waybar files and desktop entry will be backed up before replacement.")
            print("No files, directories, settings, services or devices were changed.")
            return 0
        deploy(root, home, settings_only=settings_only)
        return 0
    except (OSError, DeploymentError, UnicodeError) as exc:
        print(f"Settings deployment failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
