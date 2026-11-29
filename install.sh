#!/usr/bin/env bash
# One-command orchestrator for the Arch Hyprland desktop.
# Run as normal user, never as root.
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
MODE="--dry-run"
PROFILE="desktop"
ALLOW_AUR=0

while (( $# )); do
    case "$1" in
        --dry-run|--apply)
            if [[ "$MODE" != "--dry-run" || "$1" == "--dry-run" && "${MODE_SET:-0}" == 1 ]]; then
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
        --allow-aur)
            ALLOW_AUR=1
            shift
            ;;
        *)
            echo "Usage: ./install.sh [--dry-run|--apply] [--profile NAME] [--allow-aur]" >&2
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

for required in scripts/install/install-base.sh scripts/install/install_applications.py scripts/install/deploy-hyprland-config.sh scripts/install/enable-wol.sh scripts/install/enable-core-services.sh scripts/install/mount-data-disks.sh manifests/applications.toml manifests/storage-mounts.tsv systemd/arch-hyprland-desktop-wol.service; do
    if [[ ! -f "$ROOT/$required" ]]; then
        echo "Refusing: missing installer component: $required" >&2
        exit 4
    fi
done
if ! command -v sudo >/dev/null 2>&1; then
    echo "Refusing: sudo is required for package installation and system service setup." >&2
    exit 3
fi

APP_ARGS=(--profile "$PROFILE")
if (( ALLOW_AUR )); then APP_ARGS+=(--allow-aur); fi

if [[ "$MODE" == "--dry-run" ]]; then
    echo "PLAN ONLY — no packages, files, disks, or services will be changed."
    sudo bash "$ROOT/scripts/install/install-base.sh" --dry-run
    python "$ROOT/scripts/install/install_applications.py" --dry-run "${APP_ARGS[@]}"
    bash "$ROOT/scripts/install/deploy-hyprland-config.sh" --dry-run
    bash "$ROOT/scripts/install/enable-wol.sh" --dry-run
    bash "$ROOT/scripts/install/enable-core-services.sh" --dry-run
    sudo bash "$ROOT/scripts/install/mount-data-disks.sh" --dry-run
    echo "Selected application profile: $PROFILE"
    echo "The apply run upgrades Arch, installs the base and selected application profiles, deploys the Hyprland Lua config, enables Wake-on-LAN and core services, and configures only the explicitly allowlisted data disks."
    echo "AUR packages are never enabled by default; --allow-aur requires an existing paru installation."
    echo "The installer never partitions or formats disks and never accesses or modifies /mnt/storage."
    if (( ALLOW_AUR )); then
        echo "Review the plan, then run: ./install.sh --apply --profile $PROFILE --allow-aur"
    else
        echo "Review the plan, then run: ./install.sh --apply --profile $PROFILE"
    fi
    exit 0
fi

# Run application availability checks before the first system change.
python "$ROOT/scripts/install/install_applications.py" --dry-run "${APP_ARGS[@]}"

printf '%s\n' \
    "This will:" \
    "  1. Upgrade Arch and install the base package manifest." \
    "  2. Install application profile: $PROFILE." \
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

sudo -v
sudo bash "$ROOT/scripts/install/install-base.sh" --apply
python "$ROOT/scripts/install/install_applications.py" --apply --yes "${APP_ARGS[@]}"
bash "$ROOT/scripts/install/deploy-hyprland-config.sh" --apply
sudo bash "$ROOT/scripts/install/enable-wol.sh" --apply
sudo bash "$ROOT/scripts/install/mount-data-disks.sh" --apply
sudo bash "$ROOT/scripts/install/enable-core-services.sh" --apply

echo
echo "Installation completed."
echo "Configured allowlisted data disks are mounted now and set to mount at boot."
echo "Reboot when convenient to start the configured graphical session."
echo "No reboot was initiated."
