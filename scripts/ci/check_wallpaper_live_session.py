#!/usr/bin/env python3
"""Read-only readiness probe for live Wallpaper acceptance in a Hyprland session."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

PROTECTED = Path("/mnt/storage")


def _socket_owned_by_user(path: Path, uid: int) -> bool:
    try:
        info = path.lstat()
    except OSError:
        return False
    return path.is_socket() and info.st_uid == uid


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


def collect() -> dict[str, object]:
    uid = os.getuid()
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{uid}"))
    report: dict[str, object] = {
        "read_only": True,
        "session_detected": False,
        "status": "no_live_session",
        "checks": {},
        "blockers": [],
        "notes": [
            "This probe does not change wallpapers, reload services, capture the screen, or modify configuration.",
            "A green readiness result is not visual acceptance; it only confirms live interfaces can be queried.",
        ],
    }
    blockers: list[str] = report["blockers"]  # type: ignore[assignment]
    checks: dict[str, object] = report["checks"]  # type: ignore[assignment]

    if runtime == PROTECTED or PROTECTED in runtime.parents:
        blockers.append("Runtime directory resolves inside protected /mnt/storage.")
        report["status"] = "unsafe_runtime_path"
        return report
    try:
        runtime_info = runtime.stat()
        runtime_owned = runtime_info.st_uid == uid and runtime.is_dir()
    except OSError:
        runtime_owned = False
    checks["runtime_directory"] = {"path": str(runtime), "owned_by_current_user": runtime_owned}
    if not runtime_owned:
        blockers.append("The current user's XDG runtime directory is unavailable or not owned by the user.")
        report["status"] = "session_not_exported"
        return report

    wayland_display = os.environ.get("WAYLAND_DISPLAY", "")
    if not wayland_display:
        blockers.append("WAYLAND_DISPLAY is not exported; run this probe from a terminal inside the graphical session.")
        report["status"] = "session_not_exported"
        return report
    wayland_socket = Path(wayland_display)
    if not wayland_socket.is_absolute():
        wayland_socket = runtime / wayland_socket
    try:
        wayland_resolved = wayland_socket.resolve(strict=False)
    except OSError:
        wayland_resolved = wayland_socket
    if wayland_resolved == PROTECTED or PROTECTED in wayland_resolved.parents:
        blockers.append("Wayland socket resolves inside protected /mnt/storage.")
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
        blockers.append("HYPRLAND_INSTANCE_SIGNATURE contains unexpected path characters.")
        report["status"] = "unsafe_runtime_path"
        return report
    instance_dir = runtime / "hypr" / signature if signature else runtime / "hypr"
    hypr_socket = instance_dir / ".socket.sock"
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
    for key in ("DBUS_SESSION_BUS_ADDRESS", "XDG_CONFIG_HOME"):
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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON.")
    args = parser.parse_args()
    report = collect()
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print("Wallpaper live-session readiness")
        print(f"Status: {report['status']}")
        for key, value in report["checks"].items():
            print(f"- {key}: {value}")
        for blocker in report["blockers"]:
            print(f"BLOCKED: {blocker}")
        for note in report["notes"]:
            print(f"NOTE: {note}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
