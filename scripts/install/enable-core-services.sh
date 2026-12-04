#!/usr/bin/env bash
# Enable the core services and graphical boot target required for a usable desktop.
set -euo pipefail

MODE="${1:---dry-run}"
UNITS=(NetworkManager.service bluetooth.service sddm.service)
DEFAULT_TARGET="graphical.target"

if [[ "$MODE" != "--dry-run" && "$MODE" != "--apply" ]] || (( $# > 1 )); then
    echo "Usage: $0 [--dry-run|--apply]" >&2
    exit 2
fi

if [[ "$MODE" == "--dry-run" ]]; then
    echo "PLAN ONLY — enable the core desktop services at boot:"
    printf '  %s\n' "${UNITS[@]}"
    echo "Set the system default boot target to $DEFAULT_TARGET so SDDM can present the greeter."
    echo "No running services will be started, stopped, or changed."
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
if ! command -v systemctl >/dev/null 2>&1; then
    echo "Refusing: systemctl is unavailable." >&2
    exit 3
fi

for unit in "${UNITS[@]}" "$DEFAULT_TARGET"; do
    if ! systemctl cat "$unit" >/dev/null 2>&1; then
        echo "Refusing: required systemd unit or target is missing: $unit" >&2
        exit 4
    fi
done

# Enable the greeter for graphical boot and explicitly select that boot target.
# set-default changes only the next-boot target; it does not disrupt this session.
systemctl enable "${UNITS[@]}"
systemctl set-default "$DEFAULT_TARGET"
if [[ "$(systemctl get-default)" != "$DEFAULT_TARGET" ]]; then
    echo "Refusing: systemd did not select $DEFAULT_TARGET as the default boot target." >&2
    exit 5
fi
systemctl is-enabled --quiet sddm.service
echo "Enabled NetworkManager, Bluetooth and SDDM."
echo "Verified $DEFAULT_TARGET as the default boot target; SDDM will present the greeter at next boot."
echo "No running service was started, stopped, or restarted."
