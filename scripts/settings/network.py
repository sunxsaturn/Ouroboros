"""Safe user-level NetworkManager controls for Ouroboros Settings.

The module never reads or stores connection secrets. It lists active devices
and saved profiles, toggles the Wi-Fi radio, activates/deactivates validated
profiles, and edits bounded NetworkManager properties by profile UUID. The full
interactive editor remains available for every advanced connection property.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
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


def _validate_uuid(uuid: str) -> str:
    if not isinstance(uuid, str) or not UUID_RE.fullmatch(uuid):
        raise NetworkControlError("The selected saved connection has an invalid identifier.")
    return uuid


def connection_properties(uuid: str) -> dict[str, str]:
    """Read common connection profile properties without retrieving secrets."""
    uuid = _validate_uuid(uuid)
    fields = (
        "connection.id,connection.type,802-11-wireless.ssid,"
        "802-3-ethernet.auto-negotiate,802-3-ethernet.speed,"
        "802-3-ethernet.duplex,ipv6.method"
    )
    output = _nmcli([
        "--get-values", fields, "connection", "show", "uuid", uuid
    ])
    values = output.splitlines()
    values.extend([""] * (7 - len(values)))
    name, kind, ssid, auto, speed, duplex, ipv6 = values[:7]
    return {
        "uuid": uuid,
        "name": name,
        "type": kind,
        "ssid": ssid,
        "auto_negotiate": auto.casefold(),
        "speed": speed,
        "duplex": duplex,
        "ipv6_method": ipv6.casefold() or "auto",
    }


IPV6_METHODS = ("auto", "dhcp", "link-local", "manual", "shared", "disabled", "ignore")
DUPLEX_MODES = ("half", "full")


def update_connection(
    uuid: str,
    *,
    name: str | None = None,
    ipv6_method: str | None = None,
    auto_negotiate: bool | None = None,
    speed: int | None = None,
    duplex: str | None = None,
) -> dict[str, str]:
    """Apply a bounded subset of NetworkManager connection profile fields."""
    uuid = _validate_uuid(uuid)
    current = connection_properties(uuid)
    args: list[str] = []
    if name is not None:
        if (not isinstance(name, str) or not name.strip() or len(name) > 128
                or any(char in name for char in "\r\n\x00")):
            raise NetworkControlError("The network/profile name must contain 1–128 printable characters.")
        clean_name = name.strip()
        args.extend(["connection.id", clean_name])
        if current["type"] == "802-11-wireless":
            if len(clean_name.encode("utf-8")) > 32:
                raise NetworkControlError("A Wi-Fi network name (SSID) cannot exceed 32 UTF-8 bytes.")
            args.extend(["802-11-wireless.ssid", clean_name])
    if ipv6_method is not None:
        if ipv6_method not in IPV6_METHODS:
            raise NetworkControlError("Choose a supported NetworkManager IPv6 method.")
        args.extend(["ipv6.method", ipv6_method])
    if auto_negotiate is not None:
        if not isinstance(auto_negotiate, bool):
            raise NetworkControlError("Speed negotiation must be enabled or disabled.")
        if current["type"] != "802-3-ethernet":
            raise NetworkControlError("Speed negotiation is available only for Ethernet profiles.")
        args.extend(["802-3-ethernet.auto-negotiate", "yes" if auto_negotiate else "no"])
    if speed is not None or duplex is not None:
        if current["type"] != "802-3-ethernet":
            raise NetworkControlError("Manual speed and duplex are available only for Ethernet profiles.")
        if isinstance(speed, bool) or not isinstance(speed, int) or speed not in {
            10, 100, 1000, 2500, 5000, 10000, 20000, 25000, 40000, 50000, 100000
        }:
            raise NetworkControlError("Choose a supported Ethernet speed in Mbps.")
        if duplex not in DUPLEX_MODES:
            raise NetworkControlError("Choose Half or Full duplex.")
        args.extend(["802-3-ethernet.speed", str(speed), "802-3-ethernet.duplex", duplex])
    if not args:
        return current
    _nmcli(["connection", "modify", "uuid", uuid, *args])
    updated = connection_properties(uuid)
    if name is not None and updated["name"] != name.strip():
        raise NetworkControlError("NetworkManager did not confirm the new connection name.")
    if ipv6_method is not None and updated["ipv6_method"] != ipv6_method:
        raise NetworkControlError("NetworkManager did not confirm the IPv6 method.")
    if auto_negotiate is not None and updated["auto_negotiate"] != ("yes" if auto_negotiate else "no"):
        raise NetworkControlError("NetworkManager did not confirm the speed-negotiation setting.")
    if speed is not None and updated["speed"] != str(speed):
        raise NetworkControlError("NetworkManager did not confirm the Ethernet speed.")
    if duplex is not None and updated["duplex"].casefold() != duplex:
        raise NetworkControlError("NetworkManager did not confirm the Ethernet duplex mode.")
    return updated


def open_connection_editor(uuid: str) -> str:
    """Open nmcli's complete interactive profile editor, exposing every NetworkManager field."""
    uuid = _validate_uuid(uuid)
    terminal = shutil.which("kitty", path="/usr/bin:/bin") or shutil.which("foot", path="/usr/bin:/bin")
    nmcli = shutil.which("nmcli", path="/usr/bin:/bin")
    if not terminal or not nmcli:
        raise NetworkControlError("Install Kitty or Foot and NetworkManager to open the full profile editor.")
    try:
        subprocess.Popen(
            [terminal, "--title", "NetworkManager connection editor", "--", nmcli,
             "connection", "edit", "uuid", uuid],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            shell=False,
            env={
                "PATH": "/usr/bin:/bin",
                "HOME": os.environ.get("HOME", str(Path.home())),
                **{
                    key: os.environ[key]
                    for key in ("XDG_RUNTIME_DIR", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS")
                    if key in os.environ
                },
            },
        )
    except OSError as exc:
        raise NetworkControlError(f"Could not open NetworkManager's profile editor ({type(exc).__name__}).") from exc
    return "Opened NetworkManager's full connection editor."
