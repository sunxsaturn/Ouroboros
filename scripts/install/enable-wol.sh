#!/usr/bin/env bash
# Enables persistent magic-packet Wake-on-LAN for the reference wired NIC.
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
MODE="${1:---dry-run}"
INTERFACE="enp8s0"
UNIT="arch-hyprland-desktop-wol.service"
SOURCE="$ROOT/systemd/$UNIT"
DEST="/etc/systemd/system/$UNIT"

if [[ "$MODE" != "--dry-run" && "$MODE" != "--apply" ]]; then
    echo "Usage: $0 [--dry-run|--apply]" >&2
    exit 2
fi
if [[ ! -f "$SOURCE" ]]; then
    echo "Missing Wake-on-LAN unit: $SOURCE" >&2
    exit 2
fi

if [[ "$MODE" == "--dry-run" ]]; then
    echo "PLAN ONLY — configure magic-packet Wake-on-LAN for $INTERFACE."
    echo "The apply run installs $UNIT and enables it at boot."
    exit 0
fi

if [[ ! -r /etc/os-release ]] || ! grep -qE '^ID=arch$' /etc/os-release; then
    echo "Refusing: --apply is allowed only on Arch Linux." >&2
    exit 3
fi
if (( EUID != 0 )); then
    echo "Refusing: run --apply with sudo." >&2
    exit 3
fi
if ! command -v ethtool >/dev/null 2>&1; then
    echo "Refusing: ethtool is required." >&2
    exit 3
fi
if [[ ! -e "/sys/class/net/$INTERFACE" ]]; then
    echo "Refusing: expected wired interface $INTERFACE was not found." >&2
    exit 4
fi
if ! ethtool "$INTERFACE" | grep -Eq 'Supports Wake-on:.*g'; then
    echo "Refusing: $INTERFACE does not report magic-packet Wake-on-LAN support." >&2
    exit 4
fi

install -D -m 0644 "$SOURCE" "$DEST"
systemctl daemon-reload
systemctl enable --now "$UNIT"
ethtool "$INTERFACE" | grep -E 'Wake-on:'
echo "Magic-packet Wake-on-LAN is configured for $INTERFACE."
