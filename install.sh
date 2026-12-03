#!/usr/bin/env bash
# Ouroboros one-command Arch Linux + Hyprland workstation installer.
# Run as normal user, never as root.
set -euo pipefail

SOURCE_PATH="${BASH_SOURCE[0]:-}"
ROOT=""
if [[ -n "$SOURCE_PATH" ]]; then
    ROOT="$(cd -- "$(dirname -- "$SOURCE_PATH")" && pwd)"
fi

# Also work when this file is streamed directly from the official GitHub URL.
# In that case, fetch the complete repository before running the normal installer.
if [[ -z "$ROOT" || ! -f "$ROOT/manifests/base.txt" || ! -f "$ROOT/scripts/install/install-base.sh" ]]; then
    if (( EUID == 0 )); then
        echo "Refusing: run the Ouroboros installer as your normal desktop user, without sudo." >&2
        exit 3
    fi
    if [[ ! -r /etc/os-release ]]; then
        echo "Refusing: cannot identify the operating system." >&2
        exit 3
    fi
    # shellcheck disable=SC1091
    . /etc/os-release
    if [[ "${ID:-}" != "arch" ]]; then
        echo "Refusing: Ouroboros supports Arch Linux only." >&2
        exit 3
    fi
    if ! command -v git >/dev/null 2>&1 || ! command -v python >/dev/null 2>&1; then
        if ! command -v sudo >/dev/null 2>&1; then
            echo "Refusing: install git and python, and make sudo available, before bootstrapping." >&2
            exit 3
        fi
        sudo pacman -S --needed git python </dev/tty
    fi
    if ! command -v git >/dev/null 2>&1 || ! command -v python >/dev/null 2>&1; then
        echo "Refusing: git and python are required to download and run the complete installer." >&2
        exit 3
    fi
    WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/ouroboros-bootstrap.XXXXXXXX")"
    trap 'rm -rf -- "$WORK_DIR"' EXIT
    echo "Downloading the complete Ouroboros installer..."
    git clone --depth 1 --branch main https://github.com/sunxsaturn/ouroboros.git "$WORK_DIR/source"
    bash "$WORK_DIR/source/install.sh" "$@"
    exit $?
fi

MODE="--apply"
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
            echo "Usage: bash install.sh [--dry-run]" >&2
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

for required in \
    manifests/base.txt manifests/applications.toml \
    scripts/install/install-base.sh scripts/install/install_applications.py \
    scripts/install/disable_testing_repositories.py \
    scripts/install/discover-data-disks.py scripts/install/deploy-hyprland-config.sh scripts/install/enable-wol.sh \
    scripts/install/enable-core-services.sh scripts/install/mount-data-disks.sh \
    scripts/install/deploy-control-center.py scripts/install/deploy-settings.py \
    scripts/install/install-sddm-helper.sh \
    scripts/maintenance/config-deploy-transaction.py \
    scripts/maintenance/project-update-transaction.py \
    scripts/maintenance/backup-recovery.py scripts/maintenance/package-inventory.py \
    scripts/maintenance/sddm-privileged.py \
    scripts/control_center/__init__.py scripts/control_center/app.py \
    scripts/control_center/system_manager.py \
    scripts/settings/__init__.py scripts/settings/app.py \
    scripts/settings/appearance.py scripts/settings/network.py \
    scripts/settings/waybar.py scripts/settings/hyprland.py \
    scripts/settings/monitor_auto.py scripts/settings/keybindings.py scripts/settings/audio.py \
    scripts/settings/notifications.py scripts/settings/sddm.py scripts/settings/updates.py \
    scripts/settings/accent_portal.py \
    scripts/power_menu/__init__.py scripts/power_menu/app.py \
    scripts/wallpaper/__init__.py scripts/wallpaper/app.py \
    scripts/wallpaper/engine.py scripts/wallpaper/session.py \
    scripts/session/startup.py config/hyprland/hyprland.lua config/waybar/config.jsonc \
    config/waybar/themes/dark.css config/waybar/themes/light.css \
    config/qt-colors/dark.conf config/qt-colors/light.conf \
    config/fuzzel/themes/dark.ini config/fuzzel/themes/light.ini \
    config/zsh/.zshrc \
    config/sddm/ouroboros-glass/metadata.desktop \
    config/sddm/ouroboros-glass/theme.conf \
    config/sddm/ouroboros-glass/Main.qml \
    config/sddm/ouroboros-glass/arrow-down.svg \
    config/sddm/ouroboros-glass/.ouroboros-managed \
    polkit/org.ouroboros.sddm.policy \
    systemd/arch-hyprland-desktop-wol.service \
    systemd/user/arch-hyprland-awww.service \
    systemd/user/arch-hyprland-waybar.service \
    systemd/user/arch-hyprland-wallpaper.service \
    systemd/user/arch-hyprland-wallpaper.timer \
    systemd/user/arch-hyprland-wallpaper-restore.service; do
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

# Validate every package and deployment bundle before approval or system changes.
run_complete_preflight() {
    echo "Checking the complete Ouroboros installation plan..."
    bash "$ROOT/scripts/install/install-base.sh" --dry-run
    python "$ROOT/scripts/install/install_applications.py" --dry-run "${APP_ARGS[@]}"
    python "$ROOT/scripts/maintenance/project-update-transaction.py"
    bash "$ROOT/scripts/install/deploy-hyprland-config.sh" --dry-run
    python "$ROOT/scripts/install/deploy-control-center.py" --dry-run
    python "$ROOT/scripts/install/deploy-settings.py" --dry-run
    bash "$ROOT/scripts/install/install-sddm-helper.sh" --dry-run
    bash "$ROOT/scripts/install/enable-wol.sh" --dry-run
    bash "$ROOT/scripts/install/enable-core-services.sh" --dry-run
    bash "$ROOT/scripts/install/mount-data-disks.sh" --dry-run
}

if [[ "$MODE" == "--dry-run" ]]; then
    echo "OUROBOROS PLAN ONLY — no packages, files, disks, or services will be changed."
    run_complete_preflight
    echo ""
    echo "The single installer delivers the complete workstation: base packages, all declared apps, Hyprland defaults/keybindings, Settings, Power Menu, Wallpapers and rotation services, Control Center, SDDM theme/helper, audio/network/notification integrations and recovery tools."
    echo "Applications use official native Arch packages first; Flathub is used only for declared fallbacks. AUR is never used."
    echo "A private pre-change package inventory and phase journal are retained. Package, Flatpak, service and mount changes are not automatically rolled back."
    echo "The installer never partitions, formats or repairs disks. Every eligible supported data filesystem is discovered and configured for persistent mounting below /mnt."
    echo "To install, run bash install.sh without --dry-run; it will repeat preflight and ask for confirmation."
    exit 0
fi

# Validate every package and deployment component before the first system change.
run_complete_preflight

printf '%s\n' \
    "This will:" \
    "  1. Capture a private pre-change package inventory." \
    "  2. Upgrade Arch and install the native base package manifest." \
    "  3. Install the complete workstation application set (official native packages first; Flathub fallback only)." \
    "  4. Enable persistent magic-packet Wake-on-LAN." \
    "  5. Discover all eligible attached data filesystems and configure UUID-based persistent mounts below /mnt." \
    "  6. Enable NetworkManager, Bluetooth and SDDM at boot." \
    "  7. Deploy ~/.config/hypr/hyprland.lua through its dedicated transaction." \
    "  8. Install the read-only Control Center and Quick Start guide." \
    "  9. Install the SDDM helper, Polkit policy and Ouroboros Glass greeter theme." \
    " 10. Deploy Settings, editable keybindings, Waybar/Hyprland Studio, Power Menu and Wallpapers." \
    " 11. Install wallpaper restoration/rotation services, wallpaper accent synchronization and Zsh." \
    "" \
    "It will NOT partition, format or repair disks. System/boot/swap, unformatted, locked-encrypted and unsupported volumes are left untouched."
if [[ ! -r /dev/tty ]]; then
    echo "Refusing: interactive installation requires a terminal. Run the installer from a terminal session." >&2
    exit 3
fi
if ! IFS= read -r -p "Continue? [y/N] " answer </dev/tty; then
    echo "Refusing: could not read installation confirmation from the terminal." >&2
    exit 3
fi
case "$answer" in
    y|Y|yes|YES) ;;
    *) echo "Installation cancelled."; exit 0 ;;
esac

# curl | bash leaves stdin attached to the exhausted download pipe. From this
# point onward, interactive children must inherit the controlling terminal.
if ! exec </dev/tty; then
    echo "Refusing: could not attach installer input to the controlling terminal." >&2
    exit 3
fi

python "$ROOT/scripts/maintenance/project-update-transaction.py" --apply
sudo bash "$ROOT/scripts/install/install-sddm-helper.sh" --apply
python "$ROOT/scripts/install/deploy-control-center.py"
python "$ROOT/scripts/install/deploy-settings.py"

# Verify that the exact startup assets the Hyprland hook consumes are present.
CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"
for required in \
    "$CONFIG_HOME/waybar/config.jsonc" \
    "$CONFIG_HOME/waybar/style.css" \
    "$CONFIG_HOME/systemd/user/arch-hyprland-waybar.service" \
    "$HOME/.local/lib/arch-hyprland-desktop/settings/current/scripts/session/startup.py"; do
    if [[ ! -s "$required" ]]; then
        echo "Installation incomplete: required session asset is missing: $required" >&2
        exit 5
    fi
done
systemctl --user daemon-reload

echo
echo "Ouroboros installation completed."
echo "Settings, keybindings, all applications, Wallpapers, Power Menu, Control Center, audio/network integrations and SDDM customization are included in this install."
echo "On first Hyprland login, an existing Wallpapers Sun folder on the SSD is selected automatically when found; otherwise choose a local folder in Wallpapers."
echo "All eligible data filesystems detected during installation have been configured for persistent mounting; unavailable or unsupported volumes are skipped."
echo "Reboot when convenient to start the configured graphical session."
echo "No reboot was initiated."
