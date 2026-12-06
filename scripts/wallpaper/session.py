"""Read-only live Hyprland and Wallpaper acceptance diagnostics."""
from __future__ import annotations

import colorsys
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess

from settings import appearance, waybar as waybar_settings
from wallpaper import engine

MAX_CONFIG_BYTES = 1024 * 1024


def _has_symlink_component(path: Path) -> bool:
    absolute = Path(os.path.abspath(os.fspath(path)))
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current = current / part
        try:
            if current.is_symlink():
                return True
        except OSError:
            return True
    return False


def _socket_owned_by_user(path: Path, uid: int) -> bool:
    try:
        info = path.lstat()
    except OSError:
        return False
    return stat.S_ISSOCK(info.st_mode) and info.st_uid == uid


def _command(argv: list[str], environment: dict[str, str], timeout: int = 5):
    executable = shutil.which(argv[0], path="/usr/bin:/bin")
    if not executable:
        return None, f"{argv[0]} is unavailable"
    try:
        result = subprocess.run(
            [executable, *argv[1:]],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
            shell=False,
            env=environment,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, f"{argv[0]} could not be queried: {exc}"
    if result.returncode != 0:
        return None, (result.stderr.strip() or result.stdout.strip() or f"{argv[0]} failed")[:240]
    return result.stdout.strip(), None


def collect_session() -> dict[str, object]:
    """Check session sockets and live command interfaces without changing them."""
    uid = os.getuid()
    runtime = Path(os.path.abspath(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{uid}")))
    report: dict[str, object] = {
        "read_only": True,
        "session_detected": False,
        "status": "no_live_session",
        "checks": {},
        "blockers": [],
        "notes": [
            "This probe does not change wallpapers, reload services, capture the screen, or modify configuration.",
            "Physical CI runs under an isolated service account and is expected not to see your interactive Wayland runtime.",
            "A green readiness result only confirms live interfaces can be queried; visual acceptance still requires observing the desktop.",
        ],
    }
    blockers: list[str] = report["blockers"]  # type: ignore[assignment]
    checks: dict[str, object] = report["checks"]  # type: ignore[assignment]

    if _has_symlink_component(runtime):
        blockers.append("The runtime path is unsafe or resolves through a symlink.")
        report["status"] = "unsafe_runtime_path"
        return report
    try:
        runtime_info = runtime.stat()
        runtime_owned = stat.S_ISDIR(runtime_info.st_mode) and runtime_info.st_uid == uid
    except OSError:
        runtime_owned = False
    checks["runtime_directory"] = {"path": str(runtime), "owned_by_current_user": runtime_owned}
    if not runtime_owned:
        blockers.append(
            "No user-owned XDG runtime directory is visible to this process. "
            "This is expected for the isolated Physical CI service; run checks from the Wallpaper app in your desktop session."
        )
        report["status"] = "session_not_exported"
        return report

    wayland_display = os.environ.get("WAYLAND_DISPLAY", "")
    if not wayland_display:
        blockers.append("WAYLAND_DISPLAY is not exported; launch Wallpaper from the logged-in Hyprland desktop.")
        report["status"] = "session_not_exported"
        return report
    wayland_socket = Path(wayland_display)
    if not wayland_socket.is_absolute():
        wayland_socket = runtime / wayland_socket
    wayland_socket = Path(os.path.abspath(wayland_socket))
    if _has_symlink_component(wayland_socket):
        blockers.append("The Wayland socket path is unsafe.")
        report["status"] = "unsafe_runtime_path"
        return report
    wayland_ok = _socket_owned_by_user(wayland_socket, uid)
    checks["wayland_socket"] = {"path": str(wayland_socket), "owned_socket": wayland_ok}
    if not wayland_ok:
        blockers.append("The exported Wayland socket is missing or is not owned by the current user.")
        report["status"] = "session_not_ready"
        return report

    signature = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", "")
    if signature and (not signature.isascii() or not signature.replace("-", "").replace("_", "").isalnum()):
        blockers.append("HYPRLAND_INSTANCE_SIGNATURE contains unexpected characters.")
        report["status"] = "unsafe_runtime_path"
        return report
    instance_dir = runtime / "hypr" / signature if signature else runtime / "hypr"
    hypr_socket = instance_dir / ".socket.sock"
    if _has_symlink_component(hypr_socket):
        blockers.append("The Hyprland control socket path is unsafe.")
        report["status"] = "unsafe_runtime_path"
        return report
    hypr_ok = bool(signature) and _socket_owned_by_user(hypr_socket, uid)
    checks["hyprland_socket"] = {
        "signature_exported": bool(signature),
        "path": str(hypr_socket),
        "owned_socket": hypr_ok,
    }
    if not hypr_ok:
        blockers.append("HYPRLAND_INSTANCE_SIGNATURE or its user-owned control socket is unavailable.")
        report["status"] = "session_not_ready"
        return report

    report["session_detected"] = True
    environment = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(Path.home()),
        "XDG_RUNTIME_DIR": str(runtime),
        "WAYLAND_DISPLAY": wayland_display,
        "HYPRLAND_INSTANCE_SIGNATURE": signature,
        "LANG": "C.UTF-8",
    }
    for key in ("DBUS_SESSION_BUS_ADDRESS", "XDG_CONFIG_HOME", "XDG_STATE_HOME"):
        if key in os.environ:
            environment[key] = os.environ[key]

    hyprctl = shutil.which("hyprctl", path="/usr/bin:/bin")
    checks["hyprctl_available"] = bool(hyprctl)
    if not hyprctl:
        blockers.append("hyprctl is unavailable.")
    else:
        output, error = _command([hyprctl, "-j", "monitors"], environment)
        try:
            monitors = json.loads(output) if output is not None else None
        except json.JSONDecodeError:
            monitors = None
        monitor_ok = isinstance(monitors, list) and bool(monitors)
        checks["hyprland_monitors"] = {
            "query_ok": error is None and monitor_ok,
            "count": len(monitors) if monitor_ok else 0,
        }
        if not monitor_ok:
            blockers.append(error or "Hyprland returned no active monitors.")

    for command in ("awww", "waybar", "swaync-client", "fuzzel"):
        checks[f"{command}_available"] = shutil.which(command, path="/usr/bin:/bin") is not None

    systemctl = shutil.which("systemctl", path="/usr/bin:/bin")
    if systemctl:
        for unit in ("arch-hyprland-awww.service", "arch-hyprland-wallpaper.timer"):
            output, error = _command(
                [systemctl, "--user", "show", unit, "-p", "LoadState", "-p", "ActiveState", "--no-pager"],
                environment,
            )
            properties = {}
            if output:
                for line in output.splitlines():
                    if "=" in line:
                        key, value = line.split("=", 1)
                        properties[key] = value
            checks[unit] = properties if error is None else {"query_error": error}
    else:
        checks["user_systemd_available"] = False

    report["status"] = "ready_for_manual_visual_acceptance" if not blockers else "diagnostic_incomplete"
    return report


def _read_user_file(path: Path, home: Path) -> bytes | None:
    absolute = Path(os.path.abspath(path))
    if home not in absolute.parents or _has_symlink_component(absolute):
        raise engine.WallpaperError(f"Refusing an unsafe acceptance-check path: {path.name}.")
    try:
        info = absolute.lstat()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise engine.WallpaperError(f"Could not inspect {path.name}.") from exc
    if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_CONFIG_BYTES:
        raise engine.WallpaperError(f"Refusing a non-regular or oversized acceptance file: {path.name}.")
    return absolute.read_bytes()


def _eligible_color(value: object) -> bool:
    if not isinstance(value, str) or len(value) != 7 or not value.startswith("#"):
        return False
    try:
        rgb = tuple(int(value[index:index + 2], 16) for index in (1, 3, 5))
    except ValueError:
        return False
    hue, saturation, brightness = colorsys.rgb_to_hsv(*(channel / 255 for channel in rgb))
    degrees = hue * 360
    return not (15 <= degrees < 75 or saturation < 0.24 or brightness < 0.22 or brightness > 0.96)


def _neutral_fallback_color(value: object) -> bool:
    """Accept grayscale only when the saved palette marks explicit fallback use."""
    if not isinstance(value, str) or len(value) != 7 or not value.startswith("#"):
        return False
    try:
        rgb = tuple(int(value[index:index + 2], 16) for index in (1, 3, 5))
    except ValueError:
        return False
    return max(rgb) - min(rgb) <= 5 and 0.22 <= rgb[0] / 255 <= 0.96


def _waybar_palette_matches(
    stylesheet: str,
    palette: dict[str, object],
    home: Path | None = None,
) -> bool:
    """Compare Waybar's generated palette block, including derived contrast shades."""
    begin = "/* BEGIN ARCH HYPRLAND WALLPAPER PALETTE */"
    end = "/* END ARCH HYPRLAND WALLPAPER PALETTE */"
    if stylesheet.count(begin) != 1 or stylesheet.count(end) != 1:
        return False
    start = stylesheet.index(begin) + len(begin)
    finish = stylesheet.index(end)
    if finish <= start:
        return False
    # The managed block now contains both the SVG artwork layer and the
    # derived palette CSS. Validate the complete block so live readiness checks
    # do not mistake correctly installed Arcana icons for a stale palette.
    expected = (
        waybar_settings._arcana_waybar_icon_css(home)
        + waybar_settings._wallpaper_palette_css(
            palette, "dark", home=home
        )
    )
    if not expected.strip():
        return False
    return stylesheet[start:finish].strip() == expected.strip()

def _portal_accent_matches(accent: str, home: Path) -> bool:
    """Verify the selected user portal backend and its live standardized accent value."""
    data_home_value = os.environ.get("XDG_DATA_HOME")
    data_home = Path(data_home_value) if data_home_value else home / ".local" / "share"
    config_home_value = os.environ.get("XDG_CONFIG_HOME")
    config_home = Path(config_home_value) if config_home_value else home / ".config"
    if not data_home.is_absolute() or not config_home.is_absolute():
        return False
    try:
        descriptor = _read_user_file(
            data_home / "xdg-desktop-portal" / "portals" / "archhyprland.portal", home
        )
        service = _read_user_file(
            data_home / "dbus-1" / "services" / "org.freedesktop.impl.portal.desktop.archhyprland.service",
            home,
        )
        config = _read_user_file(
            config_home / "xdg-desktop-portal" / "hyprland-portals.conf", home
        )
        service_dropin = _read_user_file(
            config_home / "systemd" / "user" / "xdg-desktop-portal.service.d"
            / "20-arch-hyprland-accent.conf", home
        )
    except (OSError, engine.WallpaperError):
        return False
    if descriptor is None or service is None or config is None or service_dropin is None:
        return False
    descriptor_text = descriptor.decode("utf-8", errors="replace")
    service_text = service.decode("utf-8", errors="replace")
    config_text = config.decode("utf-8", errors="replace")
    dropin_text = service_dropin.decode("utf-8", errors="replace")
    if (
        "org.freedesktop.impl.portal.desktop.archhyprland" not in descriptor_text
        or "org.freedesktop.impl.portal.Settings" not in descriptor_text
        or "accent_portal.py" not in service_text
        or "org.freedesktop.impl.portal.Settings=archhyprland;gtk;" not in config_text
        or "XDG_DATA_DIRS=" not in dropin_text
        or str(data_home) not in dropin_text
    ):
        return False
    environment = {"PATH": "/usr/bin:/bin"}
    for key in ("HOME", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS"):
        if key in os.environ:
            environment[key] = os.environ[key]
    output, error = _command(
        [
            "gdbus", "call", "--session",
            "--dest", "org.freedesktop.portal.Desktop",
            "--object-path", "/org/freedesktop/portal/desktop",
            "--method", "org.freedesktop.portal.Settings.Read",
            "org.freedesktop.appearance", "accent-color",
        ],
        environment,
    )
    if error or output is None:
        return False
    components = re.findall(r"[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?", output)
    if len(components) < 3:
        return False
    try:
        actual = tuple(float(item) for item in components[-3:])
        expected = tuple(channel / 255.0 for channel in appearance._hex_rgb(accent))
    except (ValueError, appearance.AppearanceError):
        return False
    return all(abs(left - right) <= (1 / 255.0) for left, right in zip(actual, expected))


def collect_wallpaper_state(home: Path | None = None) -> dict[str, object]:
    """Inspect the current wallpaper and saved desktop appearance without writes."""
    current_home = engine._home(home)
    result: dict[str, object] = {
        "read_only": True,
        "status": "not_configured",
        "folder_available": False,
        "image_count": 0,
        "current_image_available": False,
        "image_decodes": False,
        "saved_desktop_palette_available": False,
        "accent_hues_allowed": False,
        "consumers": {},
        "blockers": [],
    }
    blockers: list[str] = result["blockers"]  # type: ignore[assignment]
    raw = engine._read(engine.preferences_path(current_home))
    if raw is None:
        blockers.append("No Wallpaper folder/settings have been saved yet.")
        return result
    try:
        preferences = engine.normalize(json.loads(raw.decode("utf-8")))
    except (UnicodeError, json.JSONDecodeError, engine.WallpaperError) as exc:
        blockers.append(f"Saved Wallpaper preferences are invalid: {exc}")
        result["status"] = "invalid_preferences"
        return result
    folder_value = str(preferences["folder"])
    if not folder_value:
        blockers.append("Choose a local wallpaper folder first.")
        return result
    try:
        folder = engine.validate_folder(folder_value)
        images = engine.scan_folder(folder)
    except engine.WallpaperError as exc:
        blockers.append(str(exc))
        result["status"] = "folder_unavailable"
        return result
    result["folder_available"] = True
    result["image_count"] = len(images)
    current_value = str(preferences["current"])
    if not current_value:
        blockers.append("Apply one image with Next so Wallpaper has a current image to verify.")
        result["status"] = "no_current_image"
        return result
    current = Path(current_value)
    if current.is_symlink() or not current.is_file() or current.parent != folder:
        blockers.append("The saved current image is missing, symlinked or outside the selected folder.")
        result["status"] = "current_image_unavailable"
        return result
    result["current_image_available"] = True

    try:
        stored_palette = engine.load_palette(current_home)
        mode = "dark"
        # Decode the active wallpaper for integrity checks, but deliberately do
        # not compare its colors with or replace the saved desktop appearance.
        engine.extract_palette(current, mode)
    except Exception as exc:
        blockers.append(f"The current image could not be decoded or the saved desktop palette read: {exc}")
        result["status"] = "image_decode_failed"
        return result
    result["image_decodes"] = True
    if not isinstance(stored_palette, dict):
        blockers.append("No automatic wallpaper-derived accent palette has been published yet. Restore the current wallpaper to regenerate it.")
        result["status"] = "palette_missing"
        return result
    result["saved_desktop_palette_available"] = True
    fallback_used = stored_palette.get("fallback_used") is True
    result["accent_hues_allowed"] = (
        (_eligible_color(stored_palette.get("accent"))
         and _eligible_color(stored_palette.get("secondary")))
        or (
            fallback_used
            and _neutral_fallback_color(stored_palette.get("accent"))
            and _neutral_fallback_color(stored_palette.get("secondary"))
        )
    )
    if not result["accent_hues_allowed"]:
        blockers.append("The saved desktop appearance palette includes a prohibited or unsuitable hue.")

    accent = str(stored_palette.get("accent", "")).lower()
    files: dict[str, Path] = {}
    try:
        appearance_files = appearance._user_files()
        _config, waybar_style, _state = waybar_settings._paths(current_home)
        files.update({
            "Waybar": waybar_style,
            "GTK 3": appearance_files["gtk3_css"],
            "GTK 4": appearance_files["gtk4_css"],
            "Fuzzel": appearance_files["fuzzel"],
            "SwayNC": appearance_files["swaync"],
            "Hyprland": appearance_files["hyprland_palette"],
            "Kitty": appearance_files["kitty_accent"],
        })
        state_root = appearance._state_file().parent / "generated"
        files["Qt 5"] = state_root / "qt5ct" / "arch-hyprland.conf"
        files["Qt 6"] = state_root / "qt6ct" / "arch-hyprland.conf"
    except Exception as exc:
        blockers.append(f"Could not resolve managed appearance paths safely: {exc}")

    consumers: dict[str, object] = {}
    optional = {
        "Qt 5": shutil.which("qt5ct", path="/usr/bin:/bin") is None,
        "Qt 6": shutil.which("qt6ct", path="/usr/bin:/bin") is None,
        "SwayNC": shutil.which("swaync-client", path="/usr/bin:/bin") is None,
        "Fuzzel": shutil.which("fuzzel", path="/usr/bin:/bin") is None,
    }
    expected = {
        "Waybar": accent,
        "GTK 3": f"@define-color accent_bg_color {accent};",
        "GTK 4": f"@define-color accent_bg_color {accent};",
        "Fuzzel": f"prompt = {accent[1:]}ff",
        "SwayNC": accent,
        "Hyprland": f"rgba({accent[1:]}ff)",
        "Kitty": f"cursor {accent}",
        "Qt 5": f"#ff{accent[1:]}",
        "Qt 6": f"#ff{accent[1:]}",
    }
    for name, path in files.items():
        try:
            data = _read_user_file(path, current_home)
            text = data.decode("utf-8", errors="replace") if data is not None else ""
            present = data is not None
            if name == "Waybar":
                matches = present and _waybar_palette_matches(text, stored_palette, current_home)
            else:
                matches = present and expected[name] in text
            if name in optional and optional[name]:
                consumers[name] = {"installed": False, "configured": present, "matches_accent": matches, "required": False}
            else:
                consumers[name] = {"installed": True, "configured": present, "matches_accent": bool(matches), "required": True}
                if not matches:
                    blockers.append(f"{name} does not match the saved desktop accent in its managed configuration.")
        except Exception as exc:
            consumers[name] = {"installed": not optional.get(name, False), "configured": False, "matches_accent": False, "required": not optional.get(name, False), "error": str(exc)}
            if not optional.get(name, False):
                blockers.append(f"{name} palette could not be verified: {exc}")
    portal_matches = _portal_accent_matches(accent, current_home)
    consumers["XDG Desktop Portal"] = {
        "installed": True,
        "configured": portal_matches,
        "matches_accent": portal_matches,
        "required": True,
    }
    if not portal_matches:
        blockers.append("XDG Desktop Portal is not publishing the saved desktop accent.")
    # Cursor artwork and accent signatures are part of the same automatic
    # palette transaction. Verify both user-visible mirrors, and require a
    # live Hyprland manager refresh when this check runs inside that session.
    cursor = engine.brand_cursor
    cursor_roots = cursor._theme_roots(current_home)
    cursor_present = [
        theme for theme in cursor_roots
        if theme.exists() and theme.is_dir() and not theme.is_symlink()
    ]
    cursor_required = bool(cursor_present)
    cursor_matches = False
    try:
        pointer_style = cursor.load_pointer_style(current_home)
        expected_cursor = cursor._palette_signature(stored_palette, pointer_style)
        manager_required = cursor._has_live_cursor_manager()
        cursor_matches = (
            len(cursor_present) == len(cursor_roots)
            and all(
                cursor._signature_matches(
                    theme,
                    expected_cursor,
                    require_manager_refresh=manager_required,
                )
                for theme in cursor_roots
            )
        )
    except Exception:
        cursor_matches = False
    consumers["Cursor (XCursor + Hyprcursor)"] = {
        "installed": bool(cursor_present),
        "configured": len(cursor_present) == len(cursor_roots),
        "matches_accent": cursor_matches,
        "required": cursor_required,
    }
    if cursor_required and not cursor_matches:
        blockers.append("The XCursor/Hyprcursor mirrors do not match the current wallpaper accent or live cursor manager.")

    # SDDM reads immutable boot-safe files, so verify the next-boot snapshot
    # separately from the user's live cursor and wallpaper configuration.
    sddm_dir = engine.SDDM_SNAPSHOT_DIR
    if sddm_dir.exists() or sddm_dir.is_symlink():
        sddm_ok = False
        try:
            directory_info = sddm_dir.lstat()
            if (
                not stat.S_ISDIR(directory_info.st_mode)
                or stat.S_ISLNK(directory_info.st_mode)
                or directory_info.st_uid != 0
                or directory_info.st_mode & 0o002
            ):
                raise ValueError("snapshot directory ownership or permissions are unsafe")
            accent_file = sddm_dir / "accent.json"
            background_file = sddm_dir / "background.png"
            accent_info = accent_file.lstat()
            background_info = background_file.lstat()
            if (
                not stat.S_ISREG(accent_info.st_mode)
                or stat.S_ISLNK(accent_info.st_mode)
                or accent_info.st_uid != 0
                or accent_info.st_size <= 0
                or accent_info.st_size > 4096
                or not stat.S_ISREG(background_info.st_mode)
                or stat.S_ISLNK(background_info.st_mode)
                or background_info.st_uid not in {0, os.getuid()}
                or background_info.st_size < 16
                or background_info.st_size > 20 * 1024 * 1024
            ):
                raise ValueError("snapshot accent or wallpaper file is unsafe")
            saved_sddm = json.loads(accent_file.read_text(encoding="utf-8"))
            sddm_cursor = sddm_dir / "icons" / cursor.CURSOR_THEME
            sddm_cursor_index = sddm_cursor / "index.theme"
            sddm_cursor_pointer = sddm_cursor / "cursors" / "left_ptr"
            for item in (sddm_cursor_index, sddm_cursor_pointer):
                info = item.lstat()
                if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode) or info.st_size <= 0:
                    raise ValueError("SDDM cursor snapshot is incomplete or unsafe")
            sddm_ok = (
                isinstance(saved_sddm, dict)
                and saved_sddm.get("schema") == 1
                and str(saved_sddm.get("accent", "")).lower() == accent
                and str(saved_sddm.get("accent_foreground", "")).lower()
                    == str(stored_palette.get("accent_foreground", "")).lower()
            )
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError):
            sddm_ok = False
        consumers["SDDM (next boot)"] = {
            "installed": True,
            "configured": sddm_ok,
            "matches_accent": sddm_ok,
            "required": True,
        }
        if not sddm_ok:
            blockers.append("The next-boot SDDM wallpaper, accent or cursor snapshot is stale or incomplete.")
    else:
        consumers["SDDM (next boot)"] = {
            "installed": False,
            "configured": False,
            "matches_accent": False,
            "required": False,
        }

    result["consumers"] = consumers
    result["status"] = "ready" if not blockers else "needs_attention"
    return result
