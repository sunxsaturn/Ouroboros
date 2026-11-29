#!/usr/bin/env bash
# Enable the core services required for a usable physical desktop.
set -euo pipefail

MODE="${1:---dry-run}"
UNITS=(NetworkManager.service bluetooth.service sddm.service)

if [[ "$MODE" != "--dry-run" && "$MODE" != "--apply" ]] || (( $# > 1 )); then
    echo "Usage: $0 [--dry-run|--apply]" >&2
    exit 2
fi

if [[ "$MODE" == "--dry-run" ]]; then
    echo "PLAN ONLY — enable the core desktop services at boot:"
    printf '  %s\n' "${UNITS[@]}"
    echo "No services will be started, stopped, or changed."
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

for unit in "${UNITS[@]}"; do
    if ! systemctl cat "$unit" >/dev/null 2>&1; then
        echo "Refusing: required service unit is missing: $unit" >&2
        exit 4
    fi
done

systemctl enable "${UNITS[@]}"
echo "Enabled core desktop services for the next boot."
echo "No service was started or stopped; the current session was not disrupted."
