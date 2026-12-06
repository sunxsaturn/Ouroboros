#!/usr/bin/env python3
"""Install the read-only Control Center into the user's local application menu."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile

SOURCE_FILES = (
    "scripts/control_center/__init__.py",
    "scripts/control_center/app.py",
    "scripts/control_center/system_manager.py",
    "scripts/maintenance/backup-recovery.py",
)
APP_ID = "org.archhyprland.ControlCenter"
INSTALL_RELATIVE = Path(".local/lib/arch-hyprland-desktop/control-center")
DESKTOP_RELATIVE = Path("applications") / f"{APP_ID}.desktop"


class DeploymentError(RuntimeError):
    pass


def _regular_source(path: Path) -> bytes:
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode):
            raise DeploymentError("A Control Center source is not a regular file.")
        return path.read_bytes()
    except OSError as exc:
        raise DeploymentError("A required Control Center source is unavailable.") from exc


def _safe_directory(path: Path, home: Path) -> None:
    if path == home or home not in path.parents:
        raise DeploymentError("Refusing an install directory outside the user's home.")
    current = home
    for part in path.relative_to(home).parts:
        current = current / part
        if current.is_symlink():
            raise DeploymentError("Refusing a symlink in the Control Center install path.")
        if current.exists() and not current.is_dir():
            raise DeploymentError("A Control Center install path component is not a directory.")


def deploy(project_root: Path, home: Path) -> Path:
    if os.geteuid() == 0:
        raise DeploymentError("Run the Control Center deployment as the normal desktop user.")
    home = home.resolve(strict=True)
    install_root = home / INSTALL_RELATIVE
    data_home_value = os.environ.get("XDG_DATA_HOME")
    data_home = Path(data_home_value) if data_home_value else home / ".local" / "share"
    if not data_home.is_absolute():
        raise DeploymentError("XDG_DATA_HOME must be an absolute path.")
    _safe_directory(data_home, home)
    desktop_path = data_home / DESKTOP_RELATIVE
    _safe_directory(install_root, home)
    _safe_directory(desktop_path.parent, home)

    payload = {relative: _regular_source(project_root / relative) for relative in SOURCE_FILES}
    digest = hashlib.sha256()
    for relative, data in payload.items():
        digest.update(relative.encode("utf-8") + b"\0" + data)
    version = digest.hexdigest()[:20]
    releases = install_root / "releases"
    release = releases / version
    _safe_directory(releases, home)

    releases.mkdir(parents=True, exist_ok=True, mode=0o755)
    if not release.exists():
        staging = Path(tempfile.mkdtemp(prefix=".control-center-", dir=releases))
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
        raise DeploymentError("The versioned Control Center release path is unsafe.")

    current = install_root / "current"
    if current.is_symlink():
        existing = current.resolve(strict=False)
        if existing.parent != releases.resolve(strict=True):
            raise DeploymentError("The existing Control Center pointer targets an unexpected location.")
    elif current.exists():
        raise DeploymentError("The existing Control Center pointer is not a symlink.")

    temporary_link = install_root / f".current-{os.getpid()}"
    try:
        temporary_link.symlink_to(Path("releases") / version)
        os.replace(temporary_link, current)
    finally:
        try:
            temporary_link.unlink()
        except FileNotFoundError:
            pass

    app_path = current / "scripts/control_center/app.py"
    # Desktop Entry Exec uses a quoted absolute executable path, not a shell.
    escaped_python = sys.executable.replace("\\", "\\\\").replace('"', '\\\"')
    escaped_app = str(app_path).replace("\\", "\\\\").replace('"', '\\\"').replace("$", "\\$").replace("`", "\\`")
    desktop = (
        "[Desktop Entry]\n"
        "Version=1.0\n"
        "Type=Application\n"
        "Name=Control Center\n"
        "Comment=Read-only workstation status and recovery visibility\n"
        f'Exec="{escaped_python}" "{escaped_app}"\n'
        "Terminal=false\n"
        "StartupNotify=true\n"
        "Categories=Settings;System;\n"
        "Icon=org.archhyprland.ControlCenter\n"
        f"StartupWMClass={APP_ID}\n"
    )
    desktop_path.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
    if desktop_path.is_symlink():
        raise DeploymentError("Refusing to replace a symlinked desktop entry.")
    fd, temp_name = tempfile.mkstemp(prefix=f".{APP_ID}-", dir=desktop_path.parent, text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(desktop)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temp_name, 0o644)
        os.replace(temp_name, desktop_path)
    finally:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
    print(f"Installed the Control Center application menu entry: {desktop_path}")
    print("Launch it as the normal desktop user; no privileged actions are available.")
    return desktop_path


def main() -> int:
    if len(sys.argv) > 2 or (len(sys.argv) == 2 and sys.argv[1] != "--dry-run"):
        print("Usage: deploy-control-center.py [--dry-run]", file=sys.stderr)
        return 2
    try:
        root = Path(__file__).resolve().parents[2]
        if os.geteuid() == 0:
            raise DeploymentError("Run the Control Center deployment as the normal desktop user.")
        if len(sys.argv) == 2:
            for relative in SOURCE_FILES:
                _regular_source(root / relative)
            home = Path.home().resolve(strict=True)
            data_home_value = os.environ.get("XDG_DATA_HOME")
            data_home = Path(data_home_value) if data_home_value else home / ".local" / "share"
            if not data_home.is_absolute():
                raise DeploymentError("XDG_DATA_HOME must be an absolute path.")
            _safe_directory(data_home, home)
            print("PLAN ONLY — the Control Center would be deployed under:")
            print(home / INSTALL_RELATIVE)
            print("Application menu entry:")
            print(data_home / DESKTOP_RELATIVE)
            print("No files, directories, symlinks or desktop entries were created.")
            return 0
        deploy(root, Path.home())
    except (OSError, DeploymentError) as exc:
        print(f"Control Center deployment failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
