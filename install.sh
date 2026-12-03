#!/usr/bin/env bash
# Ouroboros one-command Arch Linux + Hyprland workstation installer.
# Run as normal user, never as root.
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
MODE="--dry-run"
MODE_SET=0

while (( $# )); do
    case "$1" in
        --dry-run|--apply)
            if (( MODE_SET )); then
                echo "Refusing: choose exactly one of --dry-run or --apply." >&2
                exit 2
            fi
            MODE="$1"
            MODE_SET=1
            shift
            ;;
        *)
            echo "Usage: bash install.sh [--dry-run|--apply]" >&2
            exit 2
            ;;
    esac
done

if (( EUID == 0 )); then
    echo "Refusing: run bash install.sh as your normal desktop user, without sudo." >&2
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

for required in scripts/install/install-base.sh scripts/install/install_applications.py scripts/install/deploy-hyprland-config.sh scripts/install/enable-wol.sh scripts/install/enable-core-services.sh scripts/install/mount-data-disks.sh scripts/maintenance/config-deploy-transaction.py scripts/maintenance/project-update-transaction.py scripts/install/deploy-control-center.py scripts/install/deploy-settings.py scripts/install/install-sddm-helper.sh scripts/maintenance/sddm-privileged.py scripts/settings/network.py config/zsh/.zshrc polkit/org.ouroboros.sddm.policy scripts/maintenance/package-inventory.py manifests/applications.toml systemd/arch-hyprland-desktop-wol.service; do
    if [[ ! -f "$ROOT/$required" ]]; then
        echo "Refusing: missing installer component: $required" >&2
        exit 4
    fi
done
if [[ "$MODE" == "--apply" ]] && ! command -v sudo >/dev/null 2>&1; then
    echo "Refusing: sudo is required for the approved package and system-service operations." >&2
    exit 3
fi

APP_ARGS=(--flatpak-will-be-installed)

if [[ "$MODE" == "--dry-run" ]]; then
    echo "OUROBOROS PLAN ONLY — no packages, files, disks, or services will be changed."
    bash "$ROOT/scripts/install/install-base.sh" --dry-run
    python "$ROOT/scripts/install/install_applications.py" --dry-run "${APP_ARGS[@]}"
    python "$ROOT/scripts/maintenance/project-update-transaction.py"
    python "$ROOT/scripts/install/deploy-settings.py" --dry-run
    bash "$ROOT/scripts/install/install-sddm-helper.sh" --dry-run
    echo "The apply run will deploy the read-only Control Center and the user-level Settings application."
    bash "$ROOT/scripts/install/enable-wol.sh" --dry-run
    bash "$ROOT/scripts/install/enable-core-services.sh" --dry-run
    bash "$ROOT/scripts/install/mount-data-disks.sh" --dry-run
    echo "Selected application set: complete workstation (all declared applications)"
    echo "The apply run upgrades Arch, installs the base and selected applications, configures Wake-on-LAN, core services and only explicitly allowlisted data disks, then deploys the Hyprland Lua config as its final stage."
    echo "The managed Hyprland profile includes the requested Super/media shortcuts and per-app workspace/autostart rules."
    echo "Applications use official native Arch packages first; Flathub is used only for declared fallbacks. AUR is never used."
    echo "A private pre-change package inventory and phase journal are retained. The journal tracks completed stages; it does not automatically roll back packages, services or mounts."
    echo "The installer never partitions or formats disks and never accesses or modifies /mnt/storage."
    echo "Review the plan, then run: bash install.sh --apply"
    exit 0
fi

# Run application availability checks before the first system change.
python "$ROOT/scripts/install/install_applications.py" --dry-run "${APP_ARGS[@]}"

printf '%s\n' \
    "This will:" \
    "  1. Capture a private pre-change package inventory." \
    "  2. Upgrade Arch and install the native base package manifest." \
    "  3. Install the complete workstation application set (official native packages first; Flathub fallback only)." \
    "  4. Enable persistent magic-packet Wake-on-LAN." \
    "  5. Configure only explicitly allowlisted data disks for persistent mounting." \
    "  6. Enable NetworkManager, Bluetooth and SDDM at boot." \
    "  7. Deploy ~/.config/hypr/hyprland.lua through its dedicated transaction." \
    "  8. Install the read-only Control Center in your user application menu." \
    "  9. Install the fixed, restricted SDDM Polkit helper (no login-manager restart)." \
    " 10. Deploy the user-level Settings app, Waybar audio selector and light/dark styles." \
    "" \
    "It will NOT partition or format disks, guess mounts for unknown disks, or access/modify /mnt/storage."
read -r -p "Continue? [y/N] " answer
case "$answer" in
    y|Y|yes|YES) ;;
    *) echo "Installation cancelled."; exit 0 ;;
esac

python "$ROOT/scripts/maintenance/project-update-transaction.py" --apply
sudo bash "$ROOT/scripts/install/install-sddm-helper.sh" --apply
python "$ROOT/scripts/install/deploy-control-center.py"
python "$ROOT/scripts/install/deploy-settings.py"

echo
echo "Ouroboros installation completed."
echo "Any configured machine-local data-disk allowlist has been processed; without one, disk setup is safely skipped."
echo "Reboot when convenient to start the configured graphical session."
echo "No reboot was initiated."
