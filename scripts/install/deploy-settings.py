#!/usr/bin/env python3
"""Safely deploy user-local Waybar and Settings application files."""
from __future__ import annotations

import hashlib
import json
import os
import pwd
import re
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
    "VERSION",
    "scripts/accent_policy.py",
    "scripts/settings/__init__.py",
    "scripts/settings/audio.py",
    "scripts/settings/network.py",
    "scripts/settings/appearance.py",
    "scripts/settings/navigation.py",
    "scripts/settings/notifications.py",
    "scripts/settings/sddm.py",
    "scripts/settings/updates.py",
    "scripts/settings/app.py",
    "scripts/settings/waybar.py",
    "scripts/settings/hyprland.py",
    "scripts/settings/monitor_auto.py",
    "scripts/settings/keybindings.py",
    "scripts/settings/accent_portal.py",
    "scripts/maintenance/automatic-updates.py",
    "scripts/audio/__init__.py",
    "scripts/audio/volume.py",
    "config/wireplumber/51-h510-soft-mixer.conf",
    "scripts/power_menu/__init__.py",
    "scripts/power_menu/app.py",
    "scripts/brand_palette.py",
    "scripts/brand_cursor.py",
    "scripts/wallpaper/__init__.py",
    "scripts/wallpaper/engine.py",
    "scripts/wallpaper/session.py",
    "scripts/wallpaper/app.py",
    "scripts/image_viewer/__init__.py",
    "scripts/image_viewer/app.py",
    "scripts/session/startup.py",
    "systemd/user/arch-hyprland-awww.service",
    "systemd/user/arch-hyprland-waybar.service",
    "systemd/user/arch-hyprland-wallpaper.service",
    "systemd/user/arch-hyprland-wallpaper.timer",
    "systemd/user/arch-hyprland-wallpaper-restore.service",
    "systemd/user/arch-hyprland-auto-update-user.service",
    "systemd/user/arch-hyprland-auto-update-user.timer",
    "config/hyprland/hyprland.lua",
    "config/waybar/config.jsonc",
    "config/waybar/themes/dark.css",
    "config/gtk/Ouroboros-Obsidian/index.theme",
    "config/gtk/Ouroboros-Obsidian/gtk-3.0/gtk.css",
    "config/gtk/Ouroboros-Obsidian/gtk-3.0/gtk-dark.css",
    "config/gtk/Ouroboros-Obsidian/gtk-4.0/gtk.css",
    "config/gtk/Ouroboros-Obsidian/gtk-4.0/gtk-dark.css",
    "config/qt-colors/dark.conf",
    "config/fuzzel/themes/dark.ini",
    "config/zsh/.zshrc",
)
APP_ID = "org.archhyprland.Settings"
GTK_THEME = "Ouroboros-Obsidian"
GTK_THEME_SOURCE = Path("config/gtk") / GTK_THEME
GTK_THEME_FILES = (
    "index.theme",
    "gtk-3.0/gtk.css",
    "gtk-3.0/gtk-dark.css",
    "gtk-4.0/gtk.css",
    "gtk-4.0/gtk-dark.css",
)
INSTALL_RELATIVE = Path(".local/lib/arch-hyprland-desktop/settings")
DESKTOP_RELATIVE = Path("applications") / f"{APP_ID}.desktop"


class DeploymentError(RuntimeError):
    pass


def _home() -> Path:
    try:
        home = Path.home().resolve(strict=True)
    except OSError as exc:
        raise DeploymentError("The user's home directory is unavailable.") from exc
    return home


def _merge_managed_zshrc(existing: bytes | None, payload: bytes) -> bytes:
    """Insert or replace only the clearly marked Ouroboros Zsh block."""
    begin = b"# >>> Ouroboros managed Zsh configuration >>>"
    end = b"# <<< Ouroboros managed Zsh configuration <<<"
    managed = payload.strip()
    if managed.count(begin) != 1 or managed.count(end) != 1 or managed.find(end) < managed.find(begin):
        raise DeploymentError("The shipped Zsh configuration has invalid managed-block markers.")
    if existing is None:
        return managed + b"\n"
    starts = [match.start() for match in re.finditer(re.escape(begin), existing)]
    ends = [match.start() for match in re.finditer(re.escape(end), existing)]
    if not starts and not ends:
        separator = b"" if not existing or existing.endswith(b"\n") else b"\n"
        return existing + separator + b"\n" + managed + b"\n"
    if len(starts) != 1 or len(ends) != 1 or ends[0] < starts[0]:
        raise DeploymentError("The existing ~/.zshrc has an incomplete or duplicated Ouroboros block; it was left untouched.")
    finish = ends[0] + len(end)
    return existing[:starts[0]] + managed + existing[finish:]


def _configure_zsh(payload: bytes, home: Path) -> Path | None:
    """Install the managed interactive config and make Zsh the user's login shell."""
    zsh = shutil.which("zsh", path="/usr/bin:/bin")
    chsh = shutil.which("chsh", path="/usr/bin:/bin")
    sudo = shutil.which("sudo", path="/usr/bin:/bin")
    if not zsh or not chsh or not sudo:
        raise DeploymentError("Zsh, chsh and sudo must be installed before Settings deployment.")
    try:
        allowed = {
            str(Path(line.strip()).resolve())
            for line in Path("/etc/shells").read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        }
        actual_shell = str(Path(zsh).resolve())
        account = pwd.getpwuid(os.getuid())
        account_home = Path(account.pw_dir).resolve(strict=True)
    except (OSError, KeyError, UnicodeError) as exc:
        raise DeploymentError("Could not verify the current account and approved login shells.") from exc
    if actual_shell not in allowed:
        raise DeploymentError("The installed Zsh binary is not listed in /etc/shells; refusing to change the login shell.")
    if account_home != home.resolve(strict=True):
        raise DeploymentError("The current account home does not match the deployment home.")
    zshrc_path = home / ".zshrc"
    existing_zshrc = None
    if zshrc_path.exists() or zshrc_path.is_symlink():
        info = zshrc_path.lstat()
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
            raise DeploymentError("Refusing to replace a symlink or non-regular ~/.zshrc.")
        existing_zshrc = zshrc_path.read_bytes()

    merged_zshrc = _merge_managed_zshrc(existing_zshrc, payload)
    backup = _atomic_write(zshrc_path, merged_zshrc, home, mode=0o600)
    try:
        current_shell = str(Path(account.pw_shell).resolve())
    except (OSError, RuntimeError):
        current_shell = account.pw_shell
    if current_shell != actual_shell:
        try:
            # sudo already authorized the package/system transaction. Refresh its
            # credential timestamp interactively so chsh can run with root rights
            # without spawning a second PAM password prompt inside a captured pipe.
            authorization = subprocess.run(
                [sudo, "-v"],
                stdin=None,
                check=False,
                shell=False,
                timeout=120,
            )
            if authorization.returncode != 0:
                raise DeploymentError("Sudo authorization was not renewed; the login shell was left unchanged.")
            result = subprocess.run(
                [sudo, "-n", chsh, "--shell", zsh, account.pw_name],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
                shell=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise DeploymentError(
                "Could not change the login shell through sudo. "
                "The settings and Zsh configuration are preserved; rerun the installer from an interactive terminal."
            ) from exc
        if result.returncode != 0:
            detail = " ".join((result.stderr or result.stdout).split())[:240]
            raise DeploymentError(
                "Zsh configuration was installed, but the login shell was not changed. "
                + (detail or f"sudo chsh exited with status {result.returncode}.")
            )
        try:
            updated_shell = str(Path(pwd.getpwuid(os.getuid()).pw_shell).resolve())
        except (OSError, KeyError, RuntimeError):
            updated_shell = ""
        if updated_shell != actual_shell:
            raise DeploymentError("chsh completed but the account database does not report Zsh as the login shell.")
    return backup


def _safe_path(path: Path, home: Path) -> Path:
    absolute = Path(os.path.abspath(path))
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
    if resolved == home or home not in resolved.parents:
        raise DeploymentError("Refusing a settings path outside the user's home.")
    return absolute


def _read_user_regular(path: Path, home: Path) -> bytes:
    """Read a deployed user file while rejecting symlinks and non-regular files."""
    path = _safe_path(path, home)
    try:
        info = path.lstat()
    except OSError as exc:
        raise DeploymentError(f"Could not inspect existing {path.name}.") from exc
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise DeploymentError(f"Refusing to overwrite or read a non-regular Waybar file: {path.name}.")
    try:
        return path.read_bytes()
    except OSError as exc:
        raise DeploymentError(f"Could not read existing {path.name}.") from exc


def _source_bytes(project_root: Path, relative: str) -> bytes:
    path = project_root / relative
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode):
            raise DeploymentError(f"A settings source is not a regular file: {relative}")
        return path.read_bytes()
    except OSError as exc:
        raise DeploymentError(f"A required settings source is unavailable: {relative}") from exc


def _merge_waybar_config(default_data: bytes, existing_data: bytes | None) -> bytes:
    """Merge shipped audio actions and missing defaults without replacing a user's layout."""
    try:
        defaults = json.loads(default_data.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise DeploymentError("The shipped Waybar template is invalid.") from exc
    if not isinstance(defaults, dict):
        raise DeploymentError("The shipped Waybar template must be a JSON object.")
    if existing_data is None:
        return (json.dumps(defaults, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    try:
        existing = json.loads(existing_data.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise DeploymentError(
            "The existing Waybar config is not plain JSON. It has been left untouched; "
            "convert JSONC comments/custom syntax before using the managed live editor."
        ) from exc
    if not isinstance(existing, dict):
        raise DeploymentError("The existing Waybar config must be a JSON object; it was left untouched.")
    result = dict(existing)
    for key, value in defaults.items():
        if key in {"modules-left", "modules-center", "modules-right"}:
            continue
        if key not in result:
            result[key] = value
        elif isinstance(value, dict) and isinstance(result.get(key), dict):
            merged = dict(value)
            merged.update(result[key])
            result[key] = merged

    # User layout/order remains intact, but small legacy geometry clips the
    # unified Arcana artwork. Enforce the minimum readable bar and tray sizes.
    position = result.get("position", "top")
    dimension = "width" if position in {"left", "right"} else "height"
    existing_thickness = result.get(dimension, 64)
    if isinstance(existing_thickness, int) and not isinstance(existing_thickness, bool):
        result[dimension] = max(64, existing_thickness)
    else:
        result[dimension] = 64
    tray = result.get("tray")
    if isinstance(tray, dict):
        tray = dict(tray)
        tray_size = tray.get("icon-size", 52)
        tray["icon-size"] = max(52, tray_size) if isinstance(tray_size, int) and not isinstance(tray_size, bool) else 52
        result["tray"] = tray

    # Module geometry and custom properties remain user-owned. The shipped
    # presentation formats are intentionally icon-only, so update only format
    # and format-icons keys while preserving every other module option.
    for module_name, default_module in defaults.items():
        if not isinstance(default_module, dict) or not isinstance(result.get(module_name), dict):
            continue
        merged_module = dict(result[module_name])
        for field, value in default_module.items():
            if field == "format" or field.startswith("format-") or field == "format-icons":
                merged_module[field] = value
        result[module_name] = merged_module

    # The audio module uses the live 0–100 volume slider on left-click,
    # retains the device chooser on right-click and keeps scroll adjustment.
    default_audio = defaults.get("custom/audio")
    existing_audio = result.get("custom/audio")
    if isinstance(default_audio, dict) and isinstance(existing_audio, dict):
        merged_audio = dict(existing_audio)
        for action in ("exec", "return-type", "on-click",
                       "on-click-right", "on-scroll-up", "on-scroll-down"):
            if action in default_audio:
                merged_audio[action] = default_audio[action]
        result["custom/audio"] = merged_audio
    elif not isinstance(existing_audio, dict):
        raise DeploymentError("The existing custom/audio module is not an object; it was left untouched.")

    default_power = defaults.get("custom/power-menu")
    existing_power = result.get("custom/power-menu")
    if isinstance(default_power, dict) and isinstance(existing_power, dict):
        merged_power = dict(existing_power)
        for action in ("format", "exec", "interval", "tooltip", "on-click"):
            if action in default_power:
                merged_power[action] = default_power[action]
        result["custom/power-menu"] = merged_power
    elif not isinstance(existing_power, dict):
        raise DeploymentError("The existing custom/power-menu module is not an object; it was left untouched.")

    default_updates = defaults.get("custom/updates")
    existing_updates = result.get("custom/updates")
    if isinstance(default_updates, dict) and isinstance(existing_updates, dict):
        merged_updates = dict(existing_updates)
        for action in ("exec", "return-type", "interval", "on-click", "tooltip", "escape"):
            if action in default_updates:
                merged_updates[action] = default_updates[action]
        result["custom/updates"] = merged_updates
    elif not isinstance(existing_updates, dict):
        raise DeploymentError("The existing custom/updates module is not an object; it was left untouched.")

    for section in ("modules-left", "modules-center", "modules-right"):
        modules = result.get(section)
        if not isinstance(modules, list) or any(not isinstance(item, str) for item in modules):
            raise DeploymentError(
                f"The existing Waybar {section} is invalid; the user's layout was left untouched."
            )
        if len(modules) != len(set(modules)):
            raise DeploymentError(
                f"The existing Waybar {section} contains duplicate modules; it was left untouched."
            )
    # Power Menu is a fixed left-side control beside the app launcher.
    # Relocate an older copy rather than leaving duplicates in the right group.
    for section in ("modules-left", "modules-center", "modules-right"):
        result[section] = [
            item for item in result[section] if item != "custom/power-menu"
        ]
    left = result["modules-left"]
    launcher_index = left.index("custom/launcher") if "custom/launcher" in left else -1
    left.insert(launcher_index + 1, "custom/power-menu")

    for module_name in ("custom/audio", "custom/updates"):
        if not any(
            module_name in result[section]
            for section in ("modules-left", "modules-center", "modules-right")
        ):
            # Add new fixed indicators without reordering existing entries.
            result["modules-right"] = [*result["modules-right"], module_name]
    return (json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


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


def _gtk_theme_matches(target: Path, payload: dict[str, bytes]) -> bool:
    if not target.exists():
        return False
    if target.is_symlink() or not target.is_dir():
        raise DeploymentError(f"Refusing an unsafe GTK theme destination: {target}")
    for directory_name in ("gtk-3.0", "gtk-4.0"):
        directory = target / directory_name
        try:
            info = directory.lstat()
        except FileNotFoundError:
            return False
        except OSError as exc:
            raise DeploymentError(f"Could not inspect installed GTK theme directory: {directory.name}") from exc
        if not stat.S_ISDIR(info.st_mode):
            # Never follow a nested symlink while checking an existing theme.
            return False
    for relative in GTK_THEME_FILES:
        path = target / relative
        try:
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode):
                return False
            if path.read_bytes() != payload[f"{GTK_THEME_SOURCE.as_posix()}/{relative}"]:
                return False
        except FileNotFoundError:
            return False
        except OSError as exc:
            raise DeploymentError(f"Could not verify the installed GTK theme file: {path.name}") from exc
    return True


def _install_gtk_theme(
    payload: dict[str, bytes],
    data_home: Path,
    home: Path,
    backups: dict[str, Path],
) -> tuple[Path, Path]:
    """Install modern and legacy GTK theme copies with per-root rollback and dated backups."""
    targets = (
        _safe_path(data_home / "themes" / GTK_THEME, home),
        _safe_path(home / ".themes" / GTK_THEME, home),
    )
    staged: list[tuple[Path, Path]] = []
    installed: list[tuple[Path, Path | None]] = []
    try:
        for target in targets:
            parent = target.parent
            parent.mkdir(parents=True, exist_ok=True, mode=0o755)
            if target.exists() and (target.is_symlink() or not target.is_dir()):
                raise DeploymentError(f"Refusing to replace a non-directory GTK theme target: {target}")
            stage = Path(tempfile.mkdtemp(prefix=f".{GTK_THEME}-", dir=parent))
            staged.append((stage, target))
            for relative in GTK_THEME_FILES:
                key = f"{GTK_THEME_SOURCE.as_posix()}/{relative}"
                data = payload.get(key)
                if not isinstance(data, bytes) or not data or b"\\0" in data:
                    raise DeploymentError(f"A required GTK theme asset is missing or invalid: {key}")
                destination = stage / relative
                destination.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
                destination.write_bytes(data)
                destination.chmod(0o644)
            for directory in sorted(
                (path for path in stage.rglob("*") if path.is_dir()),
                key=lambda path: len(path.parts),
                reverse=True,
            ):
                directory.chmod(0o755)
            stage.chmod(0o755)

        for stage, target in staged:
            if _gtk_theme_matches(target, payload):
                shutil.rmtree(stage)
                continue
            backup = None
            if target.exists():
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                backup = target.with_name(f"{target.name}.backup.{stamp}")
                suffix = 0
                while backup.exists() or backup.is_symlink():
                    suffix += 1
                    backup = target.with_name(f"{target.name}.backup.{stamp}.{suffix}")
                os.replace(target, backup)
            try:
                os.replace(stage, target)
            except OSError:
                if backup is not None and backup.exists() and not target.exists():
                    os.replace(backup, target)
                raise
            installed.append((target, backup))
            if backup is not None:
                backup_key = "gtk-theme-xdg" if target.parent == data_home / "themes" else "gtk-theme-legacy"
                backups[backup_key] = backup
        return targets
    except Exception:
        for target, backup in reversed(installed):
            try:
                if target.exists() and target.is_dir() and not target.is_symlink():
                    shutil.rmtree(target)
                if backup is not None and backup.exists():
                    os.replace(backup, target)
            except OSError:
                pass
        raise
    finally:
        for stage, _target in staged:
            if stage.exists() and stage.is_dir() and not stage.is_symlink():
                shutil.rmtree(stage, ignore_errors=True)


def _refresh_appearance(release: Path) -> bool:
    """Apply the saved mode from the newly installed, importable Settings package."""
    command = [sys.executable, "-m", "settings.appearance", "--refresh"]
    try:
        result = subprocess.run(
            command,
            cwd=release / "scripts",
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=45,
            check=False,
            shell=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"WARNING: the GTK/Waybar appearance refresh could not run: {exc}")
        return False
    if result.stdout.strip():
        print(result.stdout.strip())
    if result.returncode != 0:
        detail = " ".join((result.stderr or "appearance refresh failed").split())[:320]
        print(f"WARNING: GTK/Waybar appearance refresh did not complete: {detail}")
        return False
    return True


def _install_h510_wireplumber_rule(
    config_home: Path,
    home: Path,
    data: bytes,
) -> tuple[bool, Path | None]:
    """Install only the H510-PRO WirePlumber rule; preserve a dated backup on change."""
    path = _safe_path(
        config_home / "wireplumber" / "wireplumber.conf.d" / "51-h510-soft-mixer.conf",
        home,
    )
    if path.exists() or path.is_symlink():
        existing = _read_user_regular(path, home)
        if existing == data:
            return False, None
    return True, _atomic_write(path, data, home)


def _restart_wireplumber_if_active() -> bool | None:
    """Reload a changed user drop-in without treating an inactive service as failure.

    True means a running service was restarted, False means restart failed, and
    None means no active user WirePlumber service was available to restart.
    """
    systemctl = shutil.which("systemctl", path="/usr/bin:/bin")
    if not systemctl or not os.environ.get("XDG_RUNTIME_DIR"):
        return None
    try:
        active = subprocess.run(
            [systemctl, "--user", "is-active", "--quiet", "wireplumber"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
            shell=False,
        )
        if active.returncode != 0:
            return None
        restarted = subprocess.run(
            [systemctl, "--user", "restart", "wireplumber"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=12,
            check=False,
            shell=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return restarted.returncode == 0


def _reload_hyprland_if_active() -> bool:
    """Activate the newly deployed media-key commands in an already-running session."""
    hyprctl = shutil.which("hyprctl", path="/usr/bin:/bin")
    if not hyprctl or not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return False
    try:
        result = subprocess.run(
            [hyprctl, "reload"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
            shell=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def _desktop_quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _enable_required_user_auto_update_timer(systemctl: str) -> None:
    """Enable and verify the persistent user Flatpak updater before deployment succeeds."""
    if not isinstance(systemctl, str) or not Path(systemctl).is_absolute():
        raise DeploymentError("A verified systemctl executable is required for unattended updates.")

    operations = (
        ("reload the user service manager", ["--user", "daemon-reload"], 8),
        (
            "enable and start the daily user Flatpak update timer",
            ["--user", "enable", "--now", "arch-hyprland-auto-update-user.timer"],
            30,
        ),
        (
            "verify that the user Flatpak update timer is enabled",
            ["--user", "is-enabled", "--quiet", "arch-hyprland-auto-update-user.timer"],
            8,
        ),
        (
            "verify that the user Flatpak update timer is active",
            ["--user", "is-active", "--quiet", "arch-hyprland-auto-update-user.timer"],
            8,
        ),
    )
    for description, arguments, timeout in operations:
        try:
            result = subprocess.run(
                [systemctl, *arguments],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
                shell=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise DeploymentError(
                f"Could not {description}; unattended user Flatpak updates are not ready: {exc}"
            ) from exc
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or f"systemctl exited with {result.returncode}").strip()
            raise DeploymentError(
                f"Could not {description}; unattended user Flatpak updates are not ready: {detail[-600:]}"
            )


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
    waybar_root = _safe_path(config_home / "waybar", home)
    data_home_value = os.environ.get("XDG_DATA_HOME")
    data_home = Path(data_home_value) if data_home_value else home / ".local" / "share"
    if not data_home.is_absolute():
        raise DeploymentError("XDG_DATA_HOME must be an absolute path.")
    data_home = _safe_path(data_home, home)
    desktop_path = _safe_path(data_home / DESKTOP_RELATIVE, home)
    portal_dirs = (
        data_home / "xdg-desktop-portal" / "portals",
        data_home / "dbus-1" / "services",
        config_home / "xdg-desktop-portal",
    )
    directories = [install_root, desktop_path.parent, *portal_dirs]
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
    gtk_theme_roots = _install_gtk_theme(payload, data_home, home, backups)
    print(f"Installed GTK 3/4 Obsidian widget theme: {gtk_theme_roots[0]}")
    print(f"Legacy GTK theme path: {gtk_theme_roots[1]}")
    wireplumber_changed, wireplumber_backup = _install_h510_wireplumber_rule(
        config_home,
        home,
        payload["config/wireplumber/51-h510-soft-mixer.conf"],
    )
    if wireplumber_backup:
        backups["wireplumber-h510-soft-mixer"] = wireplumber_backup
    if wireplumber_changed:
        wireplumber_restart = _restart_wireplumber_if_active()
        if wireplumber_restart is True:
            print("Installed the H510-PRO-specific WirePlumber software-mixer rule and restarted WirePlumber.")
        elif wireplumber_restart is False:
            print("WARNING: the H510-PRO WirePlumber rule was installed, but the active user service could not be restarted; restart WirePlumber or log in again before using the H510 final-volume controls.")
        else:
            print("Installed the H510-PRO-specific WirePlumber software-mixer rule; it will load when the user service starts.")
    python = shlex.quote(sys.executable)
    install_path = shlex.quote(str(current))
    waybar_config = payload["config/waybar/config.jsonc"].decode("utf-8")
    waybar_config = waybar_config.replace("@PYTHON@", python).replace("@SETTINGS_ROOT@", install_path)
    config_path = waybar_root / "config.jsonc"
    existing_config = None
    if config_path.exists() or config_path.is_symlink():
        existing_config = _read_user_regular(config_path, home)
    merged_config = _merge_waybar_config(waybar_config.encode("utf-8"), existing_config)
    backup = _atomic_write(config_path, merged_config, home)
    if backup:
        backups["config.jsonc"] = backup
    # A real Waybar Studio preferences file means the user has chosen a
    # deliberate theme. Otherwise install the shipped Obsidian Glass defaults
    # even when an older/default style.css is already present; _atomic_write
    # keeps a dated backup before replacing it. Settings-only retains this CSS
    # only until its saved preference is reapplied by the appearance controller.
    waybar_state = _safe_path(config_home / "arch-hyprland-desktop" / "waybar.json", home)
    if waybar_state.is_symlink() or (waybar_state.exists() and not waybar_state.is_file()):
        raise DeploymentError("The saved Waybar Studio state is not a regular file.")
    if not settings_only:
        # Re-render Waybar from the saved layout through the same validated
        # dark-only renderer used by Settings. This also backs up and removes
        # stale style-light.css/style-dark.css files from older installations.
        scripts_root = str(current / "scripts")
        if scripts_root not in sys.path:
            sys.path.insert(0, scripts_root)
        from settings import waybar as waybar_settings
        try:
            installed_fonts = waybar_settings.available_fonts() or ("Sans",)
            saved_waybar = waybar_settings.load_preferences(
                home=home,
                fonts=installed_fonts,
                nerd_font=waybar_settings.available_nerd_font(),
            )
            waybar_settings.apply_surface_style(
                saved_waybar,
                root=project_root,
                home=home,
                fonts=installed_fonts,
                nerd_font=waybar_settings.available_nerd_font(),
                reload=False,
            )
        except (OSError, ValueError, waybar_settings.WaybarSettingsError) as exc:
            raise DeploymentError(f"Could not enforce the single dark Waybar theme: {exc}") from exc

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

    power_menu_app = current / "scripts/power_menu/app.py"
    power_menu_entry = _safe_path(data_home / Path("applications/org.archhyprland.PowerMenu.desktop"), home)
    power_menu_desktop = (
        "[Desktop Entry]\n"
        "Version=1.0\n"
        "Type=Application\n"
        "Name=Power Menu\n"
        "Comment=Lock, log out, suspend, reboot or shut down\n"
        f"Exec={_desktop_quote(sys.executable)} {_desktop_quote(str(power_menu_app))}\n"
        "Terminal=false\n"
        "StartupNotify=true\n"
        "Categories=System;Settings;\n"
        "Icon=system-shutdown\n"
        "StartupWMClass=org.archhyprland.PowerMenu\n"
    )
    backup = _atomic_write(power_menu_entry, power_menu_desktop.encode("utf-8"), home)
    if backup:
        backups["power-menu-desktop-entry"] = backup

    image_viewer_app = current / "scripts/image_viewer/app.py"
    image_viewer_entry = _safe_path(
        data_home / Path("applications/org.ouroboros.ImageViewer.desktop"), home
    )
    image_viewer_desktop = (
        "[Desktop Entry]\n"
        "Version=1.0\n"
        "Type=Application\n"
        "Name=Image Viewer\n"
        "Comment=View images and inspect their pixel dimensions\n"
        f"Exec={_desktop_quote(sys.executable)} {_desktop_quote(str(image_viewer_app))} %F\n"
        "Terminal=false\n"
        "StartupNotify=true\n"
        "Categories=Graphics;Viewer;\n"
        "Icon=image-x-generic\n"
        "MimeType=image/png;image/jpeg;image/webp;image/gif;image/bmp;image/tiff;image/avif;\n"
        "StartupWMClass=org.ouroboros.ImageViewer\n"
    )
    backup = _atomic_write(
        image_viewer_entry, image_viewer_desktop.encode("utf-8"), home
    )
    if backup:
        backups["image-viewer-desktop-entry"] = backup

    if settings_only:
        appearance_refreshed = _refresh_appearance(release)
        reload_waybar()
        zsh_backup = _configure_zsh(payload["config/zsh/.zshrc"], home)
        print("Zsh is the default login shell. Open a new terminal or log in again to use it.")
        if zsh_backup:
            print(f"Preserved existing .zshrc: {zsh_backup}")
        print(f"Installed Settings application bundle: {release}")
        print(f"Installed Power Menu launcher: {power_menu_entry}")
        print(
            "Settings-only deployment refreshed the Obsidian GTK/Waybar appearance; "
            "saved Waybar Studio preferences were retained. Wallpaper launcher and rotation services were left untouched."
        )
        for name, backup in backups.items():
            print(f"Preserved existing {name}: {backup}")
        if not appearance_refreshed:
            print("WARNING: theme files are installed, but appearance activation may require a manual refresh.")
        return {"release": release, "desktop": desktop_path, "portal": portal_paths["descriptor"]}

    wallpaper_app = current / "scripts/wallpaper/app.py"
    wallpaper_entry = _safe_path(data_home / Path("applications/org.archhyprland.Wallpaper.desktop"), home)
    wallpaper_desktop = (
        "[Desktop Entry]\n"
        "Version=1.0\n"
        "Type=Application\n"
        "Name=Wallpapers\n"
        "Comment=Preview and rotate local wallpapers while keeping desktop colors stable\n"
        f"Exec={_desktop_quote(sys.executable)} {_desktop_quote(str(wallpaper_app))}\n"
        "Terminal=false\nStartupNotify=true\nCategories=Settings;DesktopSettings;\n"
        "Icon=preferences-desktop-wallpaper\nStartupWMClass=org.archhyprland.Wallpaper\n"
    )
    backup = _atomic_write(wallpaper_entry, wallpaper_desktop.encode("utf-8"), home)
    if backup:
        backups["wallpaper-desktop-entry"] = backup

    systemd_root = _safe_path(config_home / "systemd" / "user", home)
    systemd_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    # The per-user Flatpak updater is permitted to write only its Flatpak data
    # tree and private update state. Create those paths before systemd applies
    # its ProtectHome/ReadWritePaths sandbox.
    (_safe_path(home / ".local" / "share" / "flatpak", home)).mkdir(parents=True, exist_ok=True, mode=0o700)
    (_safe_path(home / ".local" / "state", home)).mkdir(parents=True, exist_ok=True, mode=0o700)
    for name in (
        "arch-hyprland-awww.service",
        "arch-hyprland-waybar.service",
        "arch-hyprland-wallpaper.service",
        "arch-hyprland-wallpaper.timer",
        "arch-hyprland-wallpaper-restore.service",
        "arch-hyprland-auto-update-user.service",
        "arch-hyprland-auto-update-user.timer",
    ):
        unit = payload[f"systemd/user/{name}"].decode("utf-8")
        unit = unit.replace("@PYTHON@", sys.executable).replace("@WALLPAPER_ROOT@", str(current))
        backup = _atomic_write(systemd_root / name, unit.encode("utf-8"), home)
        if backup:
            backups[f"systemd-{name}"] = backup
    systemctl = shutil.which("systemctl", path="/usr/bin:/bin")
    if not systemctl:
        raise DeploymentError(
            "systemctl is unavailable; the required unattended user Flatpak update timer cannot be enabled."
        )
    _enable_required_user_auto_update_timer(systemctl)

    restore_enabled = False
    waybar_enabled = False
    try:
        enabled = subprocess.run(
            [systemctl, "--user", "enable", "arch-hyprland-wallpaper-restore.service"],
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
            timeout=8, check=False, shell=False,
        )
        restore_enabled = enabled.returncode == 0
        waybar_enabled = subprocess.run(
            [systemctl, "--user", "enable", "arch-hyprland-waybar.service"],
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
            timeout=8, check=False, shell=False,
        ).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        restore_enabled = False
        waybar_enabled = False
    zsh_backup = _configure_zsh(payload["config/zsh/.zshrc"], home)
    appearance_refreshed = _refresh_appearance(release)
    print("Zsh is now the default login shell. Open a new terminal or log in again to activate it.")
    if zsh_backup:
        backups["zshrc"] = zsh_backup
    print(f"Installed Settings application menu entry: {desktop_path}")
    print(f"Installed Waybar configuration and theme files: {waybar_root}")
    print("Early wallpaper restoration is enabled for graphical sessions." if restore_enabled else "WARNING: early wallpaper restoration could not be enabled; the unit is installed but not linked into graphical-session.target.")
    print("Waybar is installed as a supervised systemd user service." if waybar_enabled else "WARNING: Waybar service could not be enabled; session startup will attempt a direct fallback.")
    print("User Flatpak automatic updates are scheduled daily; the timer is enabled and active.")
    for name, backup in backups.items():
        print(f"Preserved existing {name}: {backup}")
    reload_waybar()
    print("Audio switching uses the current PipeWire/WirePlumber session; no audio service is restarted.")
    print("Waybar was asked to reload its own configuration; PipeWire streams were not restarted.")
    print("Ouroboros Obsidian is selected for GTK 3/4; wallpaper colors supply accent roles while widget surfaces stay neutral.")
    print("Appearance changes are per-user; Waybar follows the XDG portal appearance preference.")
    if not appearance_refreshed:
        print("WARNING: theme files are installed, but appearance activation may require a manual refresh.")
    print("Qt applications may need to be restarted after theme changes.")
    if _reload_hyprland_if_active():
        print("Hyprland reloaded with the H510-aware final-output volume bindings.")
    else:
        print("Hyprland was not reloaded because no active instance was available; the new media-key bindings will load at the next session start.")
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
                print("PLAN ONLY — deploy the Settings app, Power Menu launcher, Waybar Power Menu module and wallpaper accent portal backend.")
                print(f"Application bundle: {home / INSTALL_RELATIVE}")
                print(f"Settings desktop entry: {data_home / DESKTOP_RELATIVE}")
                print(f"Portal descriptor: {data_home / 'xdg-desktop-portal/portals/archhyprland.portal'}")
                print(f"Portal preference: {config_home / 'xdg-desktop-portal/hyprland-portals.conf'}")
                print(f"Portal service drop-in: {config_home / 'systemd/user/xdg-desktop-portal.service.d/20-arch-hyprland-accent.conf'}")
                print(f"Backend user service: {config_home / 'systemd/user/arch-hyprland-accent-portal.service'}")
                print(f"Waybar config: {config_home / Path('waybar/config.jsonc')}")
                print(f"GTK theme: {data_home / 'themes' / GTK_THEME}")
                print(f"Legacy GTK theme: {home / '.themes' / GTK_THEME}")
                print("Saved Waybar Studio preferences are retained; GTK/Waybar appearance activation is included. Wallpaper services are unchanged.")
            else:
                print("PLAN ONLY — deploy the Settings and Wallpaper apps, Waybar Studio, local rotation units, early session wallpaper restore and audio selector.")
                print(f"Application bundle: {home / INSTALL_RELATIVE}")
                print(f"Waybar files: {config_home / 'waybar'}")
                print(f"GTK theme: {data_home / 'themes' / GTK_THEME}")
                print(f"Legacy GTK theme: {home / '.themes' / GTK_THEME}")
                print(f"Desktop entry: {data_home / DESKTOP_RELATIVE}")
                print(f"Wallpaper entry: {data_home / 'applications/org.archhyprland.Wallpaper.desktop'}")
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
