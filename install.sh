#!/usr/bin/env bash
# One-command orchestrator for the Arch Hyprland desktop foundation.
# Run as normal user, never as root.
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

for required in scripts/install/install-base.sh scripts/install/deploy-hyprland-config.sh scripts/install/enable-wol.sh scripts/install/enable-core-services.sh scripts/install/mount-data-disks.sh manifests/storage-mounts.tsv systemd/arch-hyprland-desktop-wol.service; do
    if [[ ! -f "$ROOT/$required" ]]; then
        echo "Refusing: missing installer component: $required" >&2
        exit 4
    fi
done

if ! command -v sudo >/dev/null 2>&1; then
    echo "Refusing: sudo is required for package installation and system service setup." >&2
    exit 3
fi

if [[ "$MODE" == "--dry-run" ]]; then
    echo "PLAN ONLY — no packages, files, disks, or services will be changed."
    sudo bash "$ROOT/scripts/install/install-base.sh" --dry-run
    bash "$ROOT/scripts/install/deploy-hyprland-config.sh" --dry-run
    bash "$ROOT/scripts/install/enable-wol.sh" --dry-run
    bash "$ROOT/scripts/install/enable-core-services.sh" --dry-run
    sudo bash "$ROOT/scripts/install/mount-data-disks.sh" --dry-run
    echo "The apply run installs base packages, deploys the Hyprland Lua config, enables magic-packet Wake-on-LAN on enp8s0, enables SDDM, and configures only the explicitly allowlisted data disks for persistent mounting."
    echo "It never partitions or formats disks and never accesses or modifies /mnt/storage."
    echo "Review the plan, then run: ./install.sh --apply"
    exit 0
fi

printf '%s\n' \
    "This will:" \
    "  1. Upgrade Arch packages and install the curated official-repository package manifest." \
    "  2. Back up and deploy ~/.config/hypr/hyprland.lua." \
    "  3. Enable persistent magic-packet Wake-on-LAN on enp8s0." \
    "  4. Configure the explicitly allowlisted data SSD for automatic mounting at boot." \
    "  5. Enable NetworkManager, Bluetooth and SDDM at boot." \
    "" \
    "It will NOT partition or format disks, guess mounts for unknown disks, or access/modify /mnt/storage."
read -r -p "Continue? [y/N] " answer
case "$answer" in
    y|Y|yes|YES) ;;
    *) echo "Installation cancelled."; exit 0 ;;
esac

sudo -v
sudo bash "$ROOT/scripts/install/install-base.sh" --apply
bash "$ROOT/scripts/install/deploy-hyprland-config.sh" --apply
sudo bash "$ROOT/scripts/install/enable-wol.sh" --apply
sudo bash "$ROOT/scripts/install/mount-data-disks.sh" --apply
sudo bash "$ROOT/scripts/install/enable-core-services.sh" --apply

echo
echo "Installation completed."
echo "Configured allowlisted data disks are mounted now and set to mount at boot."
echo "Reboot when convenient to start the configured graphical session."
echo "No reboot was initiated."
