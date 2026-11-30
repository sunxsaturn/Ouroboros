#!/usr/bin/env python3
"""Read-only status model for the Arch Hyprland Control Center.

Every external command is fixed in PROBES. No shell, root helper, arbitrary
arguments, package transaction, service mutation, mount inspection or disk
operation is exposed by this module.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Final

ROOT = Path(__file__).resolve().parents[2]
BACKUP_SCRIPT = ROOT / "scripts" / "maintenance" / "backup-recovery.py"
MAX_OUTPUT_BYTES: Final = 256 * 1024
DEFAULT_TIMEOUT: Final = 5


@dataclass(frozen=True)
class Probe:
    argv: tuple[str, ...]
    timeout: int = DEFAULT_TIMEOUT
    max_output: int = MAX_OUTPUT_BYTES


@dataclass(frozen=True)
class ProbeResult:
    available: bool
    returncode: int | None
    stdout: str = ""
    stderr: str = ""
    message: str = ""


@dataclass(frozen=True)
class StatusItem:
    group: str
    name: str
    value: str
    detail: str = ""
    state: str = "unknown"


@dataclass(frozen=True)
class StatusSnapshot:
    items: tuple[StatusItem, ...]

    def for_group(self, group: str) -> tuple[StatusItem, ...]:
        return tuple(item for item in self.items if item.group == group)


# Commands are intentionally fixed. The caller may select a key, never supply
# an executable, arguments, environment override or command string.
PROBES: Final[dict[str, Probe]] = {
    "hyprland_version": Probe(("hyprctl", "-j", "version")),
    "hyprland_monitors": Probe(("hyprctl", "-j", "monitors")),
    "audio_graph": Probe(("wpctl", "status")),
    "network_manager": Probe(("systemctl", "is-active", "NetworkManager.service")),
    "pipewire": Probe(("systemctl", "--user", "is-active", "pipewire.service")),
    "wireplumber": Probe(("systemctl", "--user", "is-active", "wireplumber.service")),
    "display_manager": Probe(("systemctl", "is-active", "sddm.service")),
    "packages": Probe(("pacman", "-Q"), timeout=10, max_output=2 * 1024 * 1024),
    "restore_status": Probe((sys.executable, str(BACKUP_SCRIPT), "status"), timeout=10),
}


class ReadOnlyError(RuntimeError):
    """The request cannot be completed within the read-only user boundary."""


def _safe_environment(probe_key: str) -> dict[str, str]:
    env = {
        "PATH": "/usr/bin:/bin",
        "LANG": "C.UTF-8",
    }
    home = str(Path.home())
    if home.startswith("/") and "\x00" not in home:
        env["HOME"] = home

    runtime = os.environ.get("XDG_RUNTIME_DIR", "")
    expected_runtime = f"/run/user/{os.geteuid()}"
    if runtime == expected_runtime and Path(runtime).is_dir():
        env["XDG_RUNTIME_DIR"] = runtime

    if probe_key in {"hyprland_version", "hyprland_monitors"}:
        for key in ("WAYLAND_DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE"):
            value = os.environ.get(key, "")
            if value and len(value) <= 256 and "\x00" not in value and "\n" not in value:
                env[key] = value

    if probe_key in {"pipewire", "wireplumber"}:
        expected_bus = f"unix:path=/run/user/{os.geteuid()}/bus"
        if os.environ.get("DBUS_SESSION_BUS_ADDRESS") == expected_bus:
            env["DBUS_SESSION_BUS_ADDRESS"] = expected_bus
    return env


def run_probe(key: str) -> ProbeResult:
    """Run one predefined read-only probe with bounded time and output."""
    if key not in PROBES:
        raise ValueError("Unknown Control Center probe.")
    probe = PROBES[key]
    executable = probe.argv[0]
    if "/" in executable:
        if not Path(executable).is_file():
            return ProbeResult(False, None, message="The required helper is unavailable.")
    elif shutil.which(executable, path="/usr/bin:/bin") is None:
        return ProbeResult(False, None, message="The required command is not installed.")

    try:
        result = subprocess.run(
            list(probe.argv),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=probe.timeout,
            check=False,
            shell=False,
            env=_safe_environment(key),
        )
    except subprocess.TimeoutExpired:
        return ProbeResult(False, None, message="The read-only check timed out.")
    except OSError:
        return ProbeResult(False, None, message="The read-only check could not start.")

    output_size = len(result.stdout.encode("utf-8", errors="replace")) + len(
        result.stderr.encode("utf-8", errors="replace")
    )
    if output_size > probe.max_output:
        return ProbeResult(False, result.returncode, message="The command output exceeded its safety limit.")
    return ProbeResult(True, result.returncode, result.stdout, result.stderr)


def _read_os_name() -> str:
    try:
        lines = Path("/etc/os-release").read_text(encoding="utf-8").splitlines()
    except OSError:
        return "Operating system unavailable"
    for line in lines:
        if line.startswith("PRETTY_NAME="):
            value = line.partition("=")[2].strip()
            if len(value) >= 2 and value[0] == value[-1] == '"':
                value = value[1:-1]
            return value[:120]
    return "Arch Linux" if any(line == "ID=arch" for line in lines) else "Linux"


def _parse_hyprland_version(result: ProbeResult) -> StatusItem:
    if not result.available or result.returncode != 0:
        return StatusItem("Desktop", "Hyprland", "Unavailable", result.message or "Active compositor could not be queried.")
    try:
        data = json.loads(result.stdout)
    except (json.JSONDecodeError, TypeError):
        return StatusItem("Desktop", "Hyprland", "Unknown", "Compositor returned invalid JSON.")
    version = data.get("version") if isinstance(data, dict) else None
    if not isinstance(version, str) or not version or len(version) > 120:
        version = "Running"
    return StatusItem("Overview", "Hyprland", version, "Read-only compositor status.", "good")


def _parse_monitors(result: ProbeResult) -> StatusItem:
    if not result.available or result.returncode != 0:
        return StatusItem("Display", "Connected displays", "Unavailable", result.message or "Monitor state could not be queried.")
    try:
        monitors = json.loads(result.stdout)
    except (json.JSONDecodeError, TypeError):
        return StatusItem("Display", "Connected displays", "Unknown", "Compositor returned invalid monitor data.")
    if not isinstance(monitors, list):
        return StatusItem("Display", "Connected displays", "Unknown", "Monitor data had an unexpected format.")
    active = []
    for monitor in monitors:
        if not isinstance(monitor, dict) or monitor.get("disabled") is True:
            continue
        name = monitor.get("name")
        width, height = monitor.get("width"), monitor.get("height")
        rate = monitor.get("refreshRate")
        if not isinstance(name, str) or not name or len(name) > 64:
            name = "Display"
        if type(width) is not int or type(height) is not int or width <= 0 or height <= 0:
            active.append(name)
            continue
        label = f"{width}×{height}"
        if isinstance(rate, (int, float)) and not isinstance(rate, bool) and 0 < rate < 1000:
            label += f" @ {rate:.2f} Hz"
        active.append(f"{name}: {label}")
    if not active:
        return StatusItem("Display", "Connected displays", "No active display reported", "Check the running compositor.", "warning")
    return StatusItem("Display", "Connected displays", "; ".join(active[:4]), "Read-only monitor query.", "good")


def _service_item(label: str, detail: str, result: ProbeResult) -> StatusItem:
    if not result.available:
        return StatusItem("System Manager", label, "Unavailable", result.message or detail)
    state = result.stdout.strip().lower()
    if state == "active" and result.returncode == 0:
        return StatusItem("System Manager", label, "Active", detail, "good")
    if state in {"inactive", "failed", "activating", "deactivating"}:
        return StatusItem("System Manager", label, state.capitalize(), detail, "warning")
    return StatusItem("System Manager", label, "Unknown", detail)


def _package_item(result: ProbeResult) -> StatusItem:
    if not result.available or result.returncode != 0:
        return StatusItem("System Manager", "Installed packages", "Unavailable", result.message or "Pacman inventory query failed.")
    rows = [line for line in result.stdout.splitlines() if line.strip()]
    return StatusItem("Overview", "Installed packages", f"{len(rows)} packages", "Count only; package names and versions are not displayed.", "good")


def _recovery_item(result: ProbeResult) -> StatusItem:
    if not result.available or result.returncode != 0:
        return StatusItem("Recovery", "Restore journal", "Status unavailable", result.message or "Read-only restore status check failed.", "warning")
    output = result.stdout
    if "No pending restore transaction." in output:
        return StatusItem("Recovery", "Restore journal", "No pending restore", "Read-only journal inspection.", "good")
    if "Pending restore journal: valid" in output:
        return StatusItem("Recovery", "Restore journal", "Pending recovery review", "A retained journal needs human inspection; no automatic action was taken.", "warning")
    return StatusItem("Recovery", "Restore journal", "Status requires review", "The read-only status helper returned an unexpected result.", "warning")


def collect_snapshot() -> StatusSnapshot:
    """Collect a compact, local-only overview without performing mutations."""
    if os.geteuid() == 0:
        raise ReadOnlyError("Run the Control Center as the normal desktop user, never with sudo.")

    items: list[StatusItem] = [
        StatusItem("Overview", "Operating system", _read_os_name(), "Read from /etc/os-release.", "good"),
        StatusItem("Overview", "Kernel", platform.release(), "Kernel release reported by Python.", "good"),
    ]

    items.append(_parse_hyprland_version(run_probe("hyprland_version")))
    items.append(_parse_monitors(run_probe("hyprland_monitors")))

    audio = run_probe("audio_graph")
    if audio.available and audio.returncode == 0:
        items.append(StatusItem("Hardware", "Audio graph", "Available", "WirePlumber responded to a read-only wpctl query.", "good"))
    else:
        items.append(StatusItem("Hardware", "Audio graph", "Unavailable", audio.message or "Audio graph could not be queried.", "warning"))

    items.extend((
        _service_item("NetworkManager", "System network service.", run_probe("network_manager")),
        _service_item("PipeWire", "User audio service.", run_probe("pipewire")),
        _service_item("WirePlumber", "User audio session manager.", run_probe("wireplumber")),
        _service_item("SDDM", "System display manager.", run_probe("display_manager")),
    ))
    items.append(_package_item(run_probe("packages")))
    items.append(_recovery_item(run_probe("restore_status")))
    items.append(StatusItem(
        "System Manager",
        "Administrative actions",
        "Not enabled in this alpha",
        "This Control Center is read-only. No privileged action broker or arbitrary command interface is exposed.",
        "unknown",
    ))
    return StatusSnapshot(tuple(items))
