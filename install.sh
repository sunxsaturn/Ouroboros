#!/usr/bin/env bash
# One-command orchestrator for the Arch Hyprland desktop.
# Run as normal user, never as root.
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
MODE="--dry-run"
PROFILE="desktop"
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
        --profile)
            if (( $# < 2 )); then echo "Missing value for --profile." >&2; exit 2; fi
            PROFILE="$2"
            shift 2
            ;;
        *)
            echo "Usage: ./install.sh [--dry-run|--apply] [--profile NAME]" >&2
            exit 2
            ;;
    esac
done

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

for required in scripts/install/install-base.sh scripts/install/install_applications.py scripts/install/deploy-hyprland-config.sh scripts/install/enable-wol.sh scripts/install/enable-core-services.sh scripts/install/mount-data-disks.sh scripts/maintenance/config-deploy-transaction.py scripts/maintenance/package-inventory.py manifests/applications.toml systemd/arch-hyprland-desktop-wol.service; do
    if [[ ! -f "$ROOT/$required" ]]; then
        echo "Refusing: missing installer component: $required" >&2
        exit 4
    fi
done
if ! command -v sudo >/dev/null 2>&1; then
    echo "Refusing: sudo is required for package installation and system service setup." >&2
    exit 3
fi

APP_ARGS=(--profile "$PROFILE" --flatpak-will-be-installed)

if [[ "$MODE" == "--dry-run" ]]; then
    echo "PLAN ONLY — no packages, files, disks, or services will be changed."
    sudo bash "$ROOT/scripts/install/install-base.sh" --dry-run
    python "$ROOT/scripts/install/install_applications.py" --dry-run "${APP_ARGS[@]}"
    python "$ROOT/scripts/maintenance/config-deploy-transaction.py"
    bash "$ROOT/scripts/install/enable-wol.sh" --dry-run
    bash "$ROOT/scripts/install/enable-core-services.sh" --dry-run
    bash "$ROOT/scripts/install/mount-data-disks.sh" --dry-run
    echo "Selected application profile: $PROFILE"
    echo "The apply run upgrades Arch, installs the base and selected applications, deploys the Hyprland Lua config, enables Wake-on-LAN and core services, and configures only the explicitly allowlisted data disks."
    echo "Applications use official native Arch packages first; Flathub is used only for declared fallbacks. AUR is never used."
    echo "The installer never partitions or formats disks and never accesses or modifies /mnt/storage."
    echo "Review the plan, then run: ./install.sh --apply --profile $PROFILE"
    exit 0
fi

# Run application availability checks before the first system change.
python "$ROOT/scripts/install/install_applications.py" --dry-run "${APP_ARGS[@]}"

printf '%s\n' \
    "This will:" \
    "  1. Upgrade Arch and install the native base package manifest." \
    "  2. Install application profile: $PROFILE (official native packages first; Flathub fallback only)." \
    "  3. Back up and deploy ~/.config/hypr/hyprland.lua." \
    "  4. Enable persistent magic-packet Wake-on-LAN on enp8s0." \
    "  5. Configure only explicitly allowlisted data disks for persistent mounting." \
    "  6. Enable NetworkManager, Bluetooth and SDDM at boot." \
    "" \
    "It will NOT partition or format disks, guess mounts for unknown disks, or access/modify /mnt/storage."
read -r -p "Continue? [y/N] " answer
case "$answer" in
    y|Y|yes|YES) ;;
    *) echo "Installation cancelled."; exit 0 ;;
esac

python "$ROOT/scripts/maintenance/package-inventory.py"
sudo -v
sudo bash "$ROOT/scripts/install/install-base.sh" --apply
python "$ROOT/scripts/install/install_applications.py" --apply --yes "${APP_ARGS[@]}"
python "$ROOT/scripts/maintenance/config-deploy-transaction.py" --apply
sudo bash "$ROOT/scripts/install/enable-wol.sh" --apply
sudo bash "$ROOT/scripts/install/mount-data-disks.sh" --apply
sudo bash "$ROOT/scripts/install/enable-core-services.sh" --apply

echo
echo "Installation completed."
echo "Any configured machine-local data-disk allowlist has been processed; without one, disk setup is safely skipped."
echo "Reboot when convenient to start the configured graphical session."
echo "No reboot was initiated."
