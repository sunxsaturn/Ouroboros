"""Safe user-level NetworkManager controls for Ouroboros Settings.

The module never reads connection secrets or changes connection profiles. It
lists active devices and saved profiles, toggles the Wi-Fi radio, and activates
or deactivates an existing profile by its validated UUID.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess

UUID_RE = re.compile(r"^[0-9a-fA-F-]{36}$")
MAX_ROWS = 128
MAX_OUTPUT = 128 * 1024


class NetworkControlError(RuntimeError):
    """A NetworkManager operation could not be completed safely."""


def _nmcli(arguments: list[str], timeout: int = 12) -> str:
    executable = shutil.which("nmcli", path="/usr/bin:/bin")
    if not executable:
        raise NetworkControlError("NetworkManager's nmcli utility is not installed.")
    args = [str(value) for value in arguments]
    if any("\x00" in value for value in args):
        raise NetworkControlError("A network argument contains an invalid character.")
    environment = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}
    for key in ("HOME", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS"):
        if key in os.environ:
            environment[key] = os.environ[key]
    try:
        result = subprocess.run(
            [executable, *args],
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
    except subprocess.TimeoutExpired as exc:
        raise NetworkControlError("NetworkManager did not respond before the timeout.") from exc
    except OSError as exc:
        raise NetworkControlError(f"NetworkManager could not be queried ({type(exc).__name__}).") from exc
    output = result.stdout[:MAX_OUTPUT]
    if result.returncode != 0:
        detail = " ".join((result.stderr or result.stdout).split())[:300]
        raise NetworkControlError(detail or "NetworkManager rejected the requested operation.")
    return output


def _split_row(line: str) -> list[str]:
    """Split nmcli terse output while honoring its backslash escapes."""
    fields: list[str] = []
    value: list[str] = []
    escaped = False
    for char in line.rstrip("\r\n"):
        if escaped:
            value.append(" " if char == "s" else char)
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == ":":
            fields.append("".join(value))
            value.clear()
        else:
            value.append(char)
    if escaped:
        value.append("\\")
    fields.append("".join(value))
    return fields


def general_state() -> str:
    value = _nmcli(["--terse", "--fields", "STATE", "general"]).strip()
    return _split_row(value)[0] if value else "unknown"


def wifi_enabled() -> bool:
    value = _nmcli(["--terse", "--fields", "WIFI", "radio"]).strip().lower()
    state = _split_row(value)[0] if value else ""
    if state not in {"enabled", "disabled"}:
        raise NetworkControlError("NetworkManager returned an unknown Wi-Fi radio state.")
    return state == "enabled"


def set_wifi_enabled(enabled: bool) -> str:
    if not isinstance(enabled, bool):
        raise NetworkControlError("Wi-Fi state must be a boolean.")
    _nmcli(["radio", "wifi", "on" if enabled else "off"])
    actual = wifi_enabled()
    if actual != enabled:
        raise NetworkControlError("NetworkManager did not confirm the requested Wi-Fi radio state.")
    return "Wi-Fi enabled." if enabled else "Wi-Fi disabled."


def list_devices() -> list[dict[str, str]]:
    output = _nmcli([
        "--terse", "--escape", "yes", "--fields",
        "DEVICE,TYPE,STATE,CONNECTION", "device", "status",
    ])
    devices = []
    for line in output.splitlines()[:MAX_ROWS]:
        if not line:
            continue
        row = _split_row(line)
        if len(row) >= 4:
            devices.append({
                "device": row[0], "type": row[1],
                "state": row[2], "connection": row[3],
            })
    return devices


def list_connections() -> list[dict[str, str]]:
    output = _nmcli([
        "--terse", "--escape", "yes", "--fields",
        "NAME,UUID,TYPE,DEVICE", "connection", "show",
    ])
    connections = []
    for line in output.splitlines()[:MAX_ROWS]:
        if not line:
            continue
        row = _split_row(line)
        if len(row) >= 4 and UUID_RE.fullmatch(row[1]):
            connections.append({
                "name": row[0], "uuid": row[1],
                "type": row[2], "device": row[3],
            })
    return connections


def list_wifi_networks() -> list[dict[str, str]]:
    if not wifi_enabled():
        return []
    output = _nmcli([
        "--terse", "--escape", "yes", "--fields",
        "IN-USE,SSID,MODE,CHAN,RATE,SIGNAL,SECURITY",
        "device", "wifi", "list", "--rescan", "yes",
    ], timeout=20)
    networks = []
    for line in output.splitlines()[:MAX_ROWS]:
        if not line:
            continue
        row = _split_row(line)
        if len(row) >= 7 and row[1]:
            networks.append({
                "in_use": row[0], "ssid": row[1], "mode": row[2],
                "channel": row[3], "rate": row[4], "signal": row[5],
                "security": row[6],
            })
    return networks


def activate_connection(uuid: str) -> str:
    if not isinstance(uuid, str) or not UUID_RE.fullmatch(uuid):
        raise NetworkControlError("The selected saved connection has an invalid identifier.")
    return _nmcli(["connection", "up", "uuid", uuid])


def deactivate_connection(uuid: str) -> str:
    if not isinstance(uuid, str) or not UUID_RE.fullmatch(uuid):
        raise NetworkControlError("The selected saved connection has an invalid identifier.")
    return _nmcli(["connection", "down", "uuid", uuid])


def overview() -> dict[str, object]:
    state = general_state()
    wifi = wifi_enabled()
    devices = list_devices()
    connections = list_connections()
    try:
        networks = list_wifi_networks() if wifi else []
        wifi_error = ""
    except NetworkControlError as exc:
        networks = []
        wifi_error = str(exc)
    return {
        "state": state,
        "wifi_enabled": wifi,
        "devices": devices,
        "connections": connections,
        "wifi_networks": networks,
        "wifi_error": wifi_error,
    }
