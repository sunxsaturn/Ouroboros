#!/usr/bin/env bash
# One-command orchestrator for the Arch Hyprland desktop foundation.
# Run as the intended desktop user, never as root.
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
MODE="${1:---dry-run}"

if (( $# > 1 )) || [[ "$MODE" != "--dry-run" && "$MODE" != "--apply" ]]; then
    echo "Usage: ./install.sh [--dry-run|--apply]" >&2
    exit 2
fi

if (( EUID == 0 )); then
    echo "Refusing: run ./install.sh as your normal desktop user, without sudo." >&2
    exit 3
fi

if [[ ! -r /etc/os-release ]]; then
    echo "Refusing: cannot identify the operating system." >&2
    exit 3
fi
# shellcheck disable=SC1091
. /etc/os-release
if [[ "${ID:-}" != "arch" ]]; then
    echo "Refusing: this installer supports Arch Linux only." >&2
    exit 3
fi

for required in scripts/install/install-base.sh scripts/install/deploy-hyprland-config.sh; do
    if [[ ! -f "$ROOT/$required" ]]; then
        echo "Refusing: missing installer component: $required" >&2
        exit 4
    fi
done

if ! command -v sudo >/dev/null 2>&1; then
    echo "Refusing: sudo is required for package installation and SDDM setup." >&2
    exit 3
fi

if [[ "$MODE" == "--dry-run" ]]; then
    echo "PLAN ONLY — no packages, files, or services will be changed."
    sudo bash "$ROOT/scripts/install/install-base.sh" --dry-run
    bash "$ROOT/scripts/install/deploy-hyprland-config.sh" --dry-run
    echo "The apply run will install the base packages, deploy the Hyprland Lua config, and enable SDDM."
    echo "It will not partition, format, mount disks, edit fstab, or modify /mnt/storage."
    echo "Review the plan, then run: ./install.sh --apply"
    exit 0
fi

printf '%s\n' \
    "This will:" \
    "  1. Upgrade Arch packages and install the curated base manifest." \
    "  2. Back up and deploy ~/.config/hypr/hyprland.lua." \
    "  3. Enable SDDM for graphical login." \
    "" \
    "It will NOT partition, format, mount disks, edit fstab, or modify /mnt/storage."
read -r -p "Continue? [y/N] " answer
case "$answer" in
    y|Y|yes|YES) ;;
    *) echo "Installation cancelled."; exit 0 ;;
esac

sudo -v
sudo bash "$ROOT/scripts/install/install-base.sh" --apply
bash "$ROOT/scripts/install/deploy-hyprland-config.sh" --apply
sudo systemctl enable sddm

echo
echo "Installation completed."
echo "Reboot when convenient to start the configured graphical session."
echo "No reboot was initiated."
