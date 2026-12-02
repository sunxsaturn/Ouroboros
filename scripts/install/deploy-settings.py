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
    "scripts/settings/sddm.py",
    "scripts/settings/updates.py",
    "scripts/settings/app.py",
    "scripts/settings/waybar.py",
    "scripts/settings/hyprland.py",
    "scripts/settings/keybindings.py",
    "scripts/settings/accent_portal.py",
    "scripts/wallpaper/__init__.py",
    "scripts/wallpaper/engine.py",
    "scripts/wallpaper/session.py",
    "scripts/wallpaper/app.py",
    "systemd/user/arch-hyprland-awww.service",
    "systemd/user/arch-hyprland-wallpaper.service",
    "systemd/user/arch-hyprland-wallpaper.timer",
    "systemd/user/arch-hyprland-wallpaper-restore.service",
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


def _portal_config_with_accent_backend(existing: bytes | None) -> bytes:
    """Merge only our Settings portal preference into a portals.conf file."""
    if existing is None:
        return (
            "[preferred]\n"
            "default=hyprland;gtk;\n"
            "org.freedesktop.impl.portal.Settings=archhyprland;gtk;\n"
        ).encode("utf-8")
    try:
        lines = existing.decode("utf-8").splitlines()
    except UnicodeError as exc:
        raise DeploymentError("The existing Hyprland portal configuration is not valid UTF-8.") from exc

    section_start = next(
        (index for index, line in enumerate(lines) if line.strip().casefold() == "[preferred]"),
        None,
    )
    if section_start is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines.extend((
            "[preferred]",
            "default=hyprland;gtk;",
            "org.freedesktop.impl.portal.Settings=archhyprland;gtk;",
        ))
        return ("\n".join(lines).rstrip() + "\n").encode("utf-8")

    section_end = next(
        (
            index for index in range(section_start + 1, len(lines))
            if lines[index].strip().startswith("[") and lines[index].strip().endswith("]")
        ),
        len(lines),
    )
    section = lines[section_start + 1:section_end]
    default_found = False
    settings_found = False
    merged: list[str] = []
    for line in section:
        key, separator, _value = line.partition("=")
        normalized_key = key.strip()
        if separator and normalized_key == "default":
            default_found = True
        if separator and normalized_key == "org.freedesktop.impl.portal.Settings":
            if settings_found:
                continue
            indent = line[:len(line) - len(line.lstrip())]
            merged.append(indent + "org.freedesktop.impl.portal.Settings=archhyprland;gtk;")
            settings_found = True
        else:
            merged.append(line)
    if not default_found:
        merged.insert(0, "default=hyprland;gtk;")
    if not settings_found:
        merged.append("org.freedesktop.impl.portal.Settings=archhyprland;gtk;")
    lines[section_start + 1:section_end] = merged
    return ("\n".join(lines).rstrip() + "\n").encode("utf-8")


def _install_accent_portal(
    current: Path,
    home: Path,
    config_home: Path,
    backups: dict[str, Path],
) -> dict[str, Path]:
    """Register the user-local wallpaper accent provider and preserve other portals."""
    data_home_value = os.environ.get("XDG_DATA_HOME")
    data_home = Path(data_home_value) if data_home_value else home / ".local" / "share"
    if not data_home.is_absolute():
        raise DeploymentError("XDG_DATA_HOME must be an absolute path.")
    data_home = _safe_path(data_home, home)

    descriptor_dir = _safe_path(data_home / "xdg-desktop-portal" / "portals", home)
    dbus_dir = _safe_path(data_home / "dbus-1" / "services", home)
    portal_config_dir = _safe_path(config_home / "xdg-desktop-portal", home)
    portal_dropin_dir = _safe_path(
        config_home / "systemd" / "user" / "xdg-desktop-portal.service.d", home
    )
    for directory in (descriptor_dir, dbus_dir, portal_config_dir, portal_dropin_dir):
        directory.mkdir(parents=True, exist_ok=True, mode=0o755)

    descriptor = descriptor_dir / "archhyprland.portal"
    descriptor_text = (
        "[portal]\n"
        "DBusName=org.freedesktop.impl.portal.desktop.archhyprland\n"
        "Interfaces=org.freedesktop.impl.portal.Settings\n"
        "UseIn=Hyprland\n"
    )
    service = dbus_dir / "org.freedesktop.impl.portal.desktop.archhyprland.service"
    executable = _desktop_quote(sys.executable)
    backend = _desktop_quote(str(current / "scripts/settings/accent_portal.py"))
    service_text = (
        "[D-BUS Service]\n"
        "Name=org.freedesktop.impl.portal.desktop.archhyprland\n"
        "SystemdService=arch-hyprland-accent-portal.service\n"
        f"Exec={executable} {backend}\n"
    )
    systemd_root = _safe_path(config_home / "systemd" / "user", home)
    systemd_root.mkdir(parents=True, exist_ok=True, mode=0o755)
    systemd_unit = systemd_root / "arch-hyprland-accent-portal.service"
    systemd_unit_text = (
        "[Unit]\n"
        "Description=Wallpaper-derived XDG Desktop Portal Settings backend\n"
        "After=dbus.service\n"
        "\n"
        "[Service]\n"
        "Type=dbus\n"
        "BusName=org.freedesktop.impl.portal.desktop.archhyprland\n"
        f"ExecStart={executable} {backend}\n"
        "Restart=on-failure\n"
        "RestartSec=2\n"
        "TimeoutStartSec=20\n"
        "\n"
        "[Install]\n"
        "WantedBy=default.target\n"
    )
    portal_config = portal_config_dir / "hyprland-portals.conf"
    if portal_config.is_symlink() or (portal_config.exists() and not portal_config.is_file()):
        raise DeploymentError("Refusing an unsafe Hyprland desktop portal configuration.")
    previous = portal_config.read_bytes() if portal_config.exists() else None
    merged_config = _portal_config_with_accent_backend(previous)

    # xdg-desktop-portal 1.20.1+ discovers backend descriptors in XDG_DATA_DIRS.
    # Scope the addition to that service, preserving the current user's data dirs.
    data_dirs = [
        item for item in os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":")
        if item and item != str(data_home)
    ]
    portal_environment = ":".join([str(data_home), *data_dirs])
    escaped_environment = (
        portal_environment.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("%", "%%")
    )
    dropin = portal_dropin_dir / "20-arch-hyprland-accent.conf"
    dropin_text = (
        "[Service]\n"
        f'Environment="XDG_DATA_DIRS={escaped_environment}"\n'
    )

    for name, path, data in (
        ("accent-portal-descriptor", descriptor, descriptor_text.encode("utf-8")),
        ("accent-portal-dbus-service", service, service_text.encode("utf-8")),
        ("accent-portal-systemd-unit", systemd_unit, systemd_unit_text.encode("utf-8")),
        ("hyprland-portals-config", portal_config, merged_config),
        ("hyprland-portal-service-dropin", dropin, dropin_text.encode("utf-8")),
    ):
        backup = _atomic_write(path, data, home)
        if backup:
            backups[name] = backup
    return {
        "descriptor": descriptor,
        "service": service,
        "systemd_unit": systemd_unit,
        "config": portal_config,
        "service_dropin": dropin,
    }


def activate_accent_backend() -> bool:
    """Enable and start the backend as a supervised user-session D-Bus service."""
    systemctl = shutil.which("systemctl", path="/usr/bin:/bin")
    if not systemctl or not os.environ.get("XDG_RUNTIME_DIR"):
        return False
    environment = {
        "PATH": "/usr/bin:/bin",
        **{
            key: os.environ[key]
            for key in ("HOME", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS")
            if key in os.environ
        },
    }
    commands = (
        [systemctl, "--user", "daemon-reload"],
        [systemctl, "--user", "enable", "arch-hyprland-accent-portal.service"],
        [systemctl, "--user", "restart", "arch-hyprland-accent-portal.service"],
    )
    try:
        for command in commands:
            result = subprocess.run(
                command,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=22,
                check=False,
                shell=False,
                env=environment,
            )
            if result.returncode != 0:
                return False
    except (OSError, subprocess.TimeoutExpired):
        return False
    return True

def reload_desktop_portal() -> bool:
    """Restart the portal frontend if it is already active; never start a new session service."""
    systemctl = shutil.which("systemctl", path="/usr/bin:/bin")
    if not systemctl or not os.environ.get("XDG_RUNTIME_DIR"):
        return False
    environment = {
        "PATH": "/usr/bin:/bin",
        **{
            key: os.environ[key]
            for key in ("HOME", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS")
            if key in os.environ
        },
    }
    try:
        subprocess.run(
            [systemctl, "--user", "daemon-reload"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
            shell=False,
            env=environment,
        )
        result = subprocess.run(
            [systemctl, "--user", "try-restart", "xdg-desktop-portal.service"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
            shell=False,
            env=environment,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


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
    data_home_value = os.environ.get("XDG_DATA_HOME")
    data_home = Path(data_home_value) if data_home_value else home / ".local" / "share"
    if not data_home.is_absolute():
        raise DeploymentError("XDG_DATA_HOME must be an absolute path.")
    data_home = _safe_path(data_home, home)
    portal_dirs = (
        data_home / "xdg-desktop-portal" / "portals",
        data_home / "dbus-1" / "services",
        config_home / "xdg-desktop-portal",
    )
    directories = [install_root, desktop_path.parent, *portal_dirs]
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

    backups: dict[str, Path] = {}
    if not settings_only:
        python = shlex.quote(sys.executable)
        install_path = shlex.quote(str(current))
        waybar_config = payload["config/waybar/config.jsonc"].decode("utf-8")
        waybar_config = waybar_config.replace("@PYTHON@", python).replace("@SETTINGS_ROOT@", install_path)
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

    portal_paths = _install_accent_portal(current, home, config_home, backups)
    backend_started = activate_accent_backend()
    portal_reloaded = reload_desktop_portal() if backend_started else False
    print(f"Registered wallpaper accent portal backend: {portal_paths['descriptor']}")
    print(f"Hyprland portal preference: {portal_paths['config']}")
    print(f"Backend user service: {portal_paths['systemd_unit']}")
    print(
        "Wallpaper accent backend is enabled and running in the user session."
        if backend_started
        else "WARNING: the accent backend could not be started by systemd; inspect its user-unit journal before relying on portal accents."
    )
    print(
        "XDG Desktop Portal was restarted." if portal_reloaded
        else "XDG Desktop Portal was not restarted because the accent backend did not start successfully."
    )

    if settings_only:
        print(f"Installed Settings application bundle: {release}")
        print(f"Installed Settings application menu entry: {desktop_path}")
        print("Settings-only deployment left Waybar files, Wallpaper launcher and rotation services untouched.")
        return {"release": release, "desktop": desktop_path, "portal": portal_paths["descriptor"]}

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
    for name in ("arch-hyprland-awww.service", "arch-hyprland-wallpaper.service", "arch-hyprland-wallpaper.timer", "arch-hyprland-wallpaper-restore.service"):
        unit = payload[f"systemd/user/{name}"].decode("utf-8")
        unit = unit.replace("@PYTHON@", sys.executable).replace("@WALLPAPER_ROOT@", str(current))
        backup = _atomic_write(systemd_root / name, unit.encode("utf-8"), home)
        if backup:
            backups[f"systemd-{name}"] = backup
    systemctl = shutil.which("systemctl")
    restore_enabled = False
    if systemctl:
        try:
            subprocess.run([systemctl, "--user", "daemon-reload"], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=5, check=False, shell=False)
            enabled = subprocess.run(
                [systemctl, "--user", "enable", "arch-hyprland-wallpaper-restore.service"],
                stdin=subprocess.DEVNULL, capture_output=True, text=True,
                timeout=8, check=False, shell=False,
            )
            restore_enabled = enabled.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            restore_enabled = False
    print(f"Installed Settings application menu entry: {desktop_path}")
    print(f"Installed Waybar configuration and theme files: {waybar_root}")
    print("Early wallpaper restoration is enabled for graphical sessions." if restore_enabled else "WARNING: early wallpaper restoration could not be enabled; the unit is installed but not linked into graphical-session.target.")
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
        data_home_value = os.environ.get("XDG_DATA_HOME")
        data_home = Path(data_home_value) if data_home_value else home / ".local" / "share"
        if not data_home.is_absolute():
            raise DeploymentError("XDG_DATA_HOME must be an absolute path.")
        data_home = _safe_path(data_home, home)
        if dry_run:
            if settings_only:
                print("PLAN ONLY — deploy only the Settings app, its launcher and the wallpaper accent portal backend.")
                print(f"Application bundle: {home / INSTALL_RELATIVE}")
                print(f"Settings desktop entry: {home / DESKTOP_RELATIVE}")
                print(f"Portal descriptor: {data_home / 'xdg-desktop-portal/portals/archhyprland.portal'}")
                print(f"Portal preference: {config_home / 'xdg-desktop-portal/hyprland-portals.conf'}")
                print(f"Portal service drop-in: {config_home / 'systemd/user/xdg-desktop-portal.service.d/20-arch-hyprland-accent.conf'}")
                print(f"Backend user service: {config_home / 'systemd/user/arch-hyprland-accent-portal.service'}")
                print("Waybar files, Wallpaper launcher and rotation services will not be changed.")
            else:
                print("PLAN ONLY — deploy the Settings and Wallpaper apps, Waybar Studio, local rotation units, early session wallpaper restore and audio selector.")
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
