#!/usr/bin/env bash
# Ouroboros one-command Arch Linux + Hyprland workstation installer.
# Run as normal user, never as root.
set -Eeuo pipefail

INSTALL_PHASE="bootstrap"
INSTALL_LOG=""
on_install_error() {
    local status=$?
    printf '\nOUROBOROS INSTALLATION FAILED (exit %s) during: %s\n' "$status" "$INSTALL_PHASE" >&2
    printf 'Failing command: %s\n' "$BASH_COMMAND" >&2
    if [[ -n "$INSTALL_LOG" ]]; then
        printf 'Diagnostic log: %s\n' "$INSTALL_LOG" >&2
    fi
    printf 'The project transaction journal, when created, records completed and failed stages. Earlier package/service/mount changes are not automatically rolled back.\n' >&2
    exit "$status"
}
trap on_install_error ERR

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
        sudo pacman -S --needed --noconfirm git python </dev/tty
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
    VERSION manifests/base.txt manifests/applications.toml config/desktop.toml \
    scripts/install/install-base.sh scripts/install/install_applications.py \
    scripts/install/disable_testing_repositories.py \
    scripts/install/discover-data-disks.py scripts/install/deploy-hyprland-config.sh scripts/install/enable-wol.sh \
    scripts/install/enable-core-services.sh scripts/install/mount-data-disks.sh \
    scripts/install/deploy-control-center.py scripts/install/deploy-settings.py \
    scripts/install/deploy-brand-assets.py scripts/install/install-auto-updates.sh \
    scripts/maintenance/automatic-updates.py \
    systemd/ouroboros-auto-update.service systemd/ouroboros-auto-update.timer \
    systemd/user/arch-hyprland-auto-update-user.service \
    systemd/user/arch-hyprland-auto-update-user.timer \
    config/gtk/Ouroboros-Obsidian/index.theme \
    config/gtk/Ouroboros-Obsidian/gtk-3.0/gtk.css \
    config/gtk/Ouroboros-Obsidian/gtk-3.0/gtk-dark.css \
    config/gtk/Ouroboros-Obsidian/gtk-4.0/gtk.css \
    config/gtk/Ouroboros-Obsidian/gtk-4.0/gtk-dark.css \
    scripts/accent_policy.py scripts/brand_palette.py \
    scripts/brand_cursor.py \
    scripts/brand_icons.py \
    brand/crest.svg \
    brand/icons/index.theme \
    brand/icons/scalable/apps/firefox.svg \
    brand/icons/scalable/apps/easyeffects.svg \
    brand/icons/scalable/apps/qpwgraph.svg \
    brand/icons/scalable/apps/guitarix.svg \
    brand/icons/scalable/apps/calf.svg \
    brand/icons/scalable/apps/steam.svg \
    brand/icons/scalable/apps/prismlauncher.svg \
    brand/icons/scalable/apps/org.prismlauncher.PrismLauncher.svg \
    brand/icons/scalable/apps/heroic.svg \
    brand/icons/scalable/apps/com.heroicgameslauncher.hgl.svg \
    brand/icons/scalable/apps/discord.svg \
    brand/icons/scalable/apps/com.discordapp.Discord.svg \
    brand/icons/scalable/apps/spotify.svg \
    brand/icons/scalable/apps/spotify-launcher.svg \
    brand/icons/scalable/apps/com.spotify.Client.svg \
    brand/icons/scalable/apps/whatsie.svg \
    brand/icons/scalable/apps/com.ktechpit.whatsie.svg \
    brand/icons/scalable/apps/reaper.svg \
    brand/icons/scalable/apps/hyprshot.svg \
    brand/icons/scalable/apps/thunar.svg \
    brand/icons/scalable/apps/org.xfce.thunar.svg \
    brand/icons/scalable/apps/utilities-terminal.svg \
    brand/icons/scalable/apps/fuzzel.svg \
    brand/icons/scalable/apps/ouroboros-settings.svg \
    brand/icons/scalable/apps/org.archhyprland.Settings.svg \
    brand/icons/scalable/apps/ouroboros-power.svg \
    brand/icons/scalable/apps/org.archhyprland.PowerMenu.svg \
    brand/icons/scalable/apps/ouroboros-wallpaper.svg \
    brand/icons/scalable/apps/org.archhyprland.Wallpaper.svg \
    brand/icons/scalable/apps/ouroboros-image-viewer.svg \
    brand/icons/scalable/apps/org.ouroboros.ImageViewer.svg \
    brand/icons/scalable/apps/ouroboros-control-center.svg \
    brand/icons/scalable/apps/org.archhyprland.ControlCenter.svg \
    brand/icons/scalable/apps/preferences-system.svg \
    brand/icons/scalable/apps/system-shutdown.svg \
    brand/icons/scalable/apps/preferences-desktop-wallpaper.svg \
    brand/icons/scalable/apps/image-x-generic.svg \
    brand/icons/scalable/apps/kitty.svg \
    brand/icons/scalable/apps/calf-plugins.svg \
    brand/icons/scalable/apps/com.github.wwmm.easyeffects.svg \
    brand/icons/scalable/apps/org.rncbc.qpwgraph.svg \
    brand/icons/scalable/apps/spotify-client.svg \
    brand/cursors/index.theme \
    brand/cursors/manifest.hl \
    brand/cursors/source/pointer.svg \
    brand/cursors/source/pointer_broadsword.svg \
    brand/cursors/source/pointer_scepter.svg \
    brand/cursors/source/pointer_quill.svg \
    brand/cursors/source/pointer_grimoire.svg \
    brand/cursors/source/selection_sword.svg \
    brand/cursors/source/text.svg \
    brand/cursors/source/busy.svg \
    brand/cursors/source/crosshair.svg \
    brand/cursors/source/move.svg \
    brand/cursors/source/grab.svg \
    brand/cursors/source/grabbed.svg \
    brand/cursors/source/resize_ew.svg \
    brand/cursors/source/resize_ns.svg \
    brand/cursors/source/resize_diag.svg \
    brand/cursors/source/resize_anti.svg \
    brand/cursors/source/forbidden.svg \
    scripts/install/install-sddm-helper.sh \
    scripts/ci/compile_python_sources.py scripts/ci/validate_manifest.py \
    scripts/ci/host_m1_complete_acceptance.py \
    scripts/maintenance/config-deploy-transaction.py \
    scripts/maintenance/project-update-transaction.py \
    scripts/maintenance/backup-recovery.py scripts/maintenance/package-inventory.py \
    scripts/maintenance/sddm-privileged.py \
    scripts/control_center/__init__.py scripts/control_center/app.py \
    scripts/control_center/system_manager.py \
    scripts/settings/__init__.py scripts/settings/app.py \
    scripts/settings/navigation.py \
    scripts/settings/appearance.py scripts/settings/network.py \
    scripts/settings/waybar.py scripts/settings/hyprland.py \
    scripts/settings/monitor_auto.py scripts/settings/keybindings.py scripts/settings/audio.py \
    scripts/settings/notifications.py scripts/settings/sddm.py scripts/settings/updates.py \
    scripts/settings/accent_portal.py \
    scripts/audio/__init__.py scripts/audio/volume.py config/wireplumber/51-h510-soft-mixer.conf \
    scripts/power_menu/__init__.py scripts/power_menu/app.py \
    scripts/wallpaper/__init__.py scripts/wallpaper/app.py \
    scripts/wallpaper/engine.py scripts/wallpaper/session.py \
    scripts/image_viewer/__init__.py scripts/image_viewer/app.py \
    scripts/session/startup.py config/hyprland/hyprland.lua config/waybar/config.jsonc \
    config/waybar/themes/dark.css \
    config/qt-colors/dark.conf \
    config/fuzzel/themes/dark.ini \
    config/zsh/.zshrc \
    config/sddm/ouroboros-glass/metadata.desktop \
    config/sddm/ouroboros-glass/theme.conf \
    config/sddm/ouroboros-glass/Main.qml \
    config/sddm/ouroboros-glass/arrow-down.svg \
    config/sddm/ouroboros-glass/.ouroboros-managed \
    config/sddm/90-ouroboros.conf \
    config/sddm/sddm.service.d/20-ouroboros-cursor-path.conf \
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
if [[ -z "${HOME:-}" || ! -d "$HOME" || ! -w "$HOME" ]]; then
    echo "Refusing: HOME must point to an existing, writable desktop-user directory." >&2
    exit 3
fi
if ! command -v python >/dev/null 2>&1 || ! command -v python3 >/dev/null 2>&1 || ! command -v bash >/dev/null 2>&1; then
    echo "Refusing: Python 3 and Bash are required to validate and run the complete installer." >&2
    exit 3
fi

# Keep a private diagnostic trail in the home filesystem, never on an external
# data disk. The package/service/mount transaction journal remains authoritative.
STATE_HOME="${XDG_STATE_HOME:-$HOME/.local/state}"
LOG_DIR="$STATE_HOME/ouroboros"
if [[ "$LOG_DIR" == "$HOME/"* && ! -L "$HOME/.local" && ! -L "$STATE_HOME" && ! -L "$LOG_DIR" ]]; then
    install -d -m 0700 -- "$LOG_DIR"
    INSTALL_LOG="$LOG_DIR/install-$(date -u +%Y%m%dT%H%M%SZ)-$.log"
    (umask 077; : > "$INSTALL_LOG")
    chmod 0600 "$INSTALL_LOG"
    exec > >(tee -a "$INSTALL_LOG") 2>&1
    echo "Private installer log: $INSTALL_LOG"
else
    echo "WARNING: a safe private log directory is unavailable; continuing without an installer log."
fi

run_phase() {
    local name="$1"
    shift
    INSTALL_PHASE="$name"
    printf '\n==> %s\n' "$INSTALL_PHASE"
    "$@"
}

APP_ARGS=(--flatpak-will-be-installed)

# Validate every package and deployment bundle before approval or system changes.
run_complete_preflight() {
    run_phase "Validate Python source syntax" python "$ROOT/scripts/ci/compile_python_sources.py"
    run_phase "Validate fixed package/application manifests and safety defaults" python "$ROOT/scripts/ci/validate_manifest.py"
    run_phase "Validate shell syntax" bash -c '
        set -euo pipefail
        root="$1"
        bash -n "$root/install.sh"
        while IFS= read -r -d "" script; do bash -n "$script"; done < <(find "$root/scripts" -type f -name "*.sh" -print0)
    ' _ "$ROOT"
    run_phase "Preflight base packages" bash "$ROOT/scripts/install/install-base.sh" --dry-run
    run_phase "Preflight all declared applications" python "$ROOT/scripts/install/install_applications.py" --dry-run "${APP_ARGS[@]}"
    run_phase "Preflight package transaction and recovery tools" python "$ROOT/scripts/maintenance/project-update-transaction.py"
    run_phase "Preflight Hyprland deployment" bash "$ROOT/scripts/install/deploy-hyprland-config.sh" --dry-run
    run_phase "Preflight Control Center deployment" python "$ROOT/scripts/install/deploy-control-center.py" --dry-run
    run_phase "Preflight Settings, Waybar and wallpaper deployment" python "$ROOT/scripts/install/deploy-settings.py" --dry-run
    run_phase "Preflight original Arcana icon and cursor themes" python "$ROOT/scripts/install/deploy-brand-assets.py" --dry-run
    run_phase "Preflight SDDM helper and theme" bash "$ROOT/scripts/install/install-sddm-helper.sh" --dry-run
    run_phase "Preflight unattended Arch and Flatpak updates" bash "$ROOT/scripts/install/install-auto-updates.sh" --dry-run
    run_phase "Preflight Wake-on-LAN configuration" bash "$ROOT/scripts/install/enable-wol.sh" --dry-run
    run_phase "Preflight core services" bash "$ROOT/scripts/install/enable-core-services.sh" --dry-run
    run_phase "Preflight safe data-volume mounting" bash "$ROOT/scripts/install/mount-data-disks.sh" --dry-run
    INSTALL_PHASE="preflight complete"
}

if [[ "$MODE" == "--dry-run" ]]; then
    echo "OUROBOROS PLAN ONLY — no packages, files, disks, or services will be changed."
    run_complete_preflight
    echo ""
    echo "Preflight completed successfully. No package, file, service, mount or disk changes were made."
    echo "The single installer delivers the complete workstation: base packages, all declared apps, Hyprland defaults/keybindings, Settings, Power Menu, Wallpapers and rotation services, Control Center, SDDM theme/helper, audio/network/notification integrations and recovery tools."
    echo "Applications use official native Arch packages first; Flathub is used only for declared fallbacks. AUR is never used."
    echo "A private pre-change package inventory and phase journal are retained. Package, Flatpak, service and mount changes are not automatically rolled back."
    echo "The installer never partitions, formats or repairs disks. All eligible supported data filesystems are configured for UUID-based persistent mounting below /mnt, regardless of drive model or data mountpoint; root, boot, EFI, swap, unformatted, locked-encrypted, unsupported and system-owned filesystems are skipped. No boot-time fsck is scheduled."
    echo "To install, run bash install.sh without --dry-run; it will repeat preflight and proceed automatically without a confirmation prompt."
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
    "  5. Discover all eligible supported data filesystems and configure UUID-based persistent mounts below /mnt, regardless of drive model or data mountpoint." \
    "  6. Enable NetworkManager, Bluetooth and SDDM at boot." \
    "  7. Deploy ~/.config/hypr/hyprland.lua through its dedicated transaction." \
    "  8. Install the read-only Control Center and Quick Start guide." \
    "  9. Install the SDDM helper, Polkit policy and Ouroboros Glass greeter theme." \
    " 10. Deploy Settings, editable keybindings, Waybar/Hyprland Studio, Power Menu and Wallpapers." \
    " 11. Install wallpaper restoration/rotation services, wallpaper accent synchronization and Zsh." \
    " 12. Install complete Arcana icon families and wallpaper-synchronized cursor artwork." \
    "" \
    "It will NOT partition, format or repair disks. Root, boot, EFI, swap, unformatted, locked-encrypted, unsupported and system-owned filesystems are skipped; all eligible supported data filesystems are included regardless of model or mountpoint."
if [[ ! -r /dev/tty ]]; then
    echo "Refusing: interactive installation requires a terminal. Run the installer from a terminal session." >&2
    exit 3
fi
echo "Automatic installation mode: unattended; no yes/no confirmation prompts will be presented."
echo "Sudo may request your account password as needed to authorize privileged system operations."
echo "Disk formatting, partitioning and filesystem repair are not part of this installer and remain unavailable."

# curl | bash leaves stdin attached to the exhausted download pipe. From this
# point onward, sudo may request the desktop user's password on the controlling terminal.
if ! exec </dev/tty; then
    echo "Refusing: could not attach installer input to the controlling terminal." >&2
    exit 3
fi

run_phase "Apply journaled package, application, Wake-on-LAN, storage and core-service stages" python "$ROOT/scripts/maintenance/project-update-transaction.py" --apply
run_phase "Verify every declared base package and all 15 workstation applications" python "$ROOT/scripts/ci/host_m1_complete_acceptance.py"
run_phase "Install restricted SDDM helper, policy and greeter theme" sudo bash "$ROOT/scripts/install/install-sddm-helper.sh" --apply
run_phase "Install unattended Arch and system Flatpak updates" sudo bash "$ROOT/scripts/install/install-auto-updates.sh" --apply
run_phase "Deploy read-only Control Center" python "$ROOT/scripts/install/deploy-control-center.py"
run_phase "Deploy Settings, Waybar, Wallpapers and Zsh" python "$ROOT/scripts/install/deploy-settings.py"
run_phase "Deploy complete Ouroboros Arcana icon families and sword-only cursor glyphs" python "$ROOT/scripts/install/deploy-brand-assets.py"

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
run_phase "Reload the user service manager" systemctl --user daemon-reload
run_phase "Enable supervised Waybar service" systemctl --user enable arch-hyprland-waybar.service
run_phase "Verify supervised Waybar service is enabled" systemctl --user is-enabled --quiet arch-hyprland-waybar.service
run_phase "Enable graphical-session wallpaper restoration" systemctl --user enable arch-hyprland-wallpaper-restore.service
run_phase "Verify graphical-session wallpaper restoration is enabled" systemctl --user is-enabled --quiet arch-hyprland-wallpaper-restore.service
run_phase "Enable daily user Flatpak updates" systemctl --user enable --now arch-hyprland-auto-update-user.timer
run_phase "Verify daily user Flatpak updates are enabled" systemctl --user is-enabled --quiet arch-hyprland-auto-update-user.timer
run_phase "Verify daily user Flatpak update timer is active" systemctl --user is-active --quiet arch-hyprland-auto-update-user.timer
for binary in waybar awww-daemon zsh fastfetch firefox steam spotify-launcher flatpak easyeffects python3; do
    if ! command -v "$binary" >/dev/null 2>&1; then
        echo "Installation incomplete: required desktop executable is missing: $binary" >&2
        exit 6
    fi
done
run_phase "Verify all 15 applications and approved package origins" python "$ROOT/scripts/install/install_applications.py" --verify
run_phase "Verify complete desktop configuration, themes, launchers and user services" bash -c '
    set -euo pipefail
    home="$1"
    config_home="${XDG_CONFIG_HOME:-$home/.config}"
    data_home="${XDG_DATA_HOME:-$home/.local/share}"
    current="$home/.local/lib/arch-hyprland-desktop/settings/current"
    required=(
        "$config_home/hypr/hyprland.lua"
        "$config_home/waybar/config.jsonc"
        "$config_home/waybar/style.css"
        "$home/.zshrc"
        "$current/scripts/settings/__init__.py"
        "$current/scripts/settings/app.py"
        "$current/scripts/settings/appearance.py"
        "$current/scripts/settings/navigation.py"
        "$current/scripts/settings/waybar.py"
        "$current/scripts/settings/accent_portal.py"
        "$current/scripts/settings/keybindings.py"
        "$current/scripts/settings/monitor_auto.py"
        "$current/scripts/settings/hyprland.py"
        "$current/scripts/settings/audio.py"
        "$current/scripts/audio/__init__.py"
        "$current/scripts/audio/volume.py"
        "$current/config/wireplumber/51-h510-soft-mixer.conf"
        "$config_home/wireplumber/wireplumber.conf.d/51-h510-soft-mixer.conf"
        "$current/scripts/settings/network.py"
        "$current/scripts/settings/notifications.py"
        "$current/scripts/settings/sddm.py"
        "$current/scripts/settings/updates.py"
        "$current/scripts/maintenance/automatic-updates.py"
        "$current/scripts/power_menu/app.py"
        "$current/scripts/wallpaper/app.py"
        "$current/scripts/wallpaper/engine.py"
        "$current/scripts/wallpaper/session.py"
        "$current/scripts/image_viewer/__init__.py"
        "$current/scripts/image_viewer/app.py"
        "$current/scripts/wallpaper/__init__.py"
        "$current/scripts/power_menu/__init__.py"
        "$current/config/hyprland/hyprland.lua"
        "$current/scripts/session/startup.py"
        "$current/config/waybar/themes/dark.css"
        "$current/config/fuzzel/themes/dark.ini"
        "$current/config/qt-colors/dark.conf"
        "$config_home/systemd/user/arch-hyprland-awww.service"
        "$config_home/systemd/user/arch-hyprland-waybar.service"
        "$config_home/systemd/user/arch-hyprland-wallpaper.service"
        "$config_home/systemd/user/arch-hyprland-wallpaper.timer"
        "$config_home/systemd/user/arch-hyprland-wallpaper-restore.service"
        "$config_home/systemd/user/arch-hyprland-auto-update-user.service"
        "$config_home/systemd/user/arch-hyprland-auto-update-user.timer"
        "$config_home/systemd/user/arch-hyprland-accent-portal.service"
        "/usr/lib/ouroboros/automatic-updates.py"
        "$current/config/zsh/.zshrc"
        "/usr/share/sddm/themes/ouroboros-glass/metadata.desktop"
        "/usr/share/sddm/themes/ouroboros-glass/theme.conf"
        "/usr/share/sddm/themes/ouroboros-glass/Main.qml"
        "/usr/share/sddm/themes/ouroboros-glass/arrow-down.svg"
        "/etc/sddm.conf.d/90-ouroboros.conf"
        "/usr/libexec/ouroboros-sddm-settings"
        "/usr/share/polkit-1/actions/org.ouroboros.sddm.policy"
        "$data_home/applications/org.archhyprland.Settings.desktop"
        "$data_home/applications/org.archhyprland.PowerMenu.desktop"
        "$data_home/applications/org.archhyprland.Wallpaper.desktop"
        "$data_home/applications/org.archhyprland.ControlCenter.desktop"
        "$data_home/icons/Ouroboros-Arcana/index.theme"
        "$data_home/icons/Ouroboros-Arcana/scalable/apps/firefox.svg"
        "$data_home/icons/Ouroboros-Arcana/templates/scalable/apps/firefox.svg"
        "$data_home/icons/Ouroboros-Arcana/scalable/apps/cockos-reaper.svg"
        "$data_home/icons/Ouroboros-Arcana/scalable/mimetypes/application-pdf.svg"
        "$data_home/icons/Ouroboros-Arcana/scalable/places/folder.svg"
        "$data_home/icons/Ouroboros-Arcana/scalable/devices/drive-harddisk.svg"
        "$data_home/icons/Ouroboros-Arcana/scalable/status/dialog-error.svg"
        "$data_home/icons/Ouroboros-Arcana/scalable/actions/edit-copy.svg"
        "$data_home/icons/Ouroboros-Arcana/scalable/categories/applications-office.svg"
        "$data_home/icons/Ouroboros-Arcana/scalable/emblems/emblem-default.svg"
        "$data_home/icons/Ouroboros-Cursor/index.theme"
        "$data_home/icons/Ouroboros-Cursor/manifest.hl"
        "$data_home/icons/Ouroboros-Cursor/cursors/left_ptr"
        "$data_home/icons/Ouroboros-Cursor/hyprcursors/left_ptr/meta.hl"
        "$data_home/ouroboros/crest.svg"
    )
    for path in "${required[@]}"; do
        if [[ ! -s "$path" || -L "$path" ]]; then
            echo "Installation incomplete: required desktop asset is missing: $path" >&2
            exit 1
        fi
    done
    shell_path="$(getent passwd "$(id -un)" | cut -d: -f7)"
    if [[ -z "$shell_path" || "$(readlink -f -- "$shell_path")" != "$(readlink -f -- "$(command -v zsh)")" ]]; then
        echo "Installation incomplete: Zsh is not the configured login shell." >&2
        exit 1
    fi
    for unit in arch-hyprland-waybar.service arch-hyprland-wallpaper-restore.service arch-hyprland-auto-update-user.timer arch-hyprland-accent-portal.service; do
        systemctl --user is-enabled --quiet "$unit" || {
            echo "Installation incomplete: required user service is not enabled: $unit" >&2
            exit 1
        }
    done
    systemctl is-active --quiet ouroboros-auto-update.timer || {
        echo "Installation incomplete: unattended system update timer is not active." >&2
        exit 1
    }
    systemctl is-enabled --quiet ouroboros-auto-update.timer || {
        echo "Installation incomplete: unattended system update timer is not enabled." >&2
        exit 1
    }
    for unit in NetworkManager.service bluetooth.service sddm.service; do
        systemctl is-enabled --quiet "$unit" || {
            echo "Installation incomplete: required system service is not enabled: $unit" >&2
            exit 1
        }
    done
    if [[ "$(systemctl get-default)" != "graphical.target" ]]; then
        echo "Installation incomplete: graphical.target is not the default boot target; SDDM greeter may not start." >&2
        exit 1
    fi
' _ "$HOME"
for binding in 'hl.bind(mainMod .. " + Return"' 'hl.bind(mainMod .. " + E"' 'hl.bind(mainMod .. " + D"' 'hl.bind(mainMod .. " + R"' 'hl.bind("Print"' 'hl.bind(mainMod .. " + Print"' 'hl.bind(mainMod .. " + SHIFT + Print"'; do
    if ! grep -Fq -- "$binding" "$CONFIG_HOME/hypr/hyprland.lua"; then
        echo "Installation incomplete: required Hyprland keybinding is missing: $binding" >&2
        exit 7
    fi
done
if ! cmp -s -- "$ROOT/config/hyprland/hyprland.lua" "$CONFIG_HOME/hypr/hyprland.lua"; then
    echo "Installation incomplete: deployed Hyprland configuration differs from the complete tested project config." >&2
    exit 7
fi
run_phase "Verify every deployed desktop Python module without writing bytecode" bash -c '
    set -euo pipefail
    home="$1"
    roots=(
        "$home/.local/lib/arch-hyprland-desktop/settings/current/scripts"
        "$home/.local/lib/arch-hyprland-desktop/control-center/current/scripts"
    )
    count=0
    for root in "${roots[@]}"; do
        if [[ ! -d "$root" ]]; then
            echo "Installation incomplete: deployed Python source directory is missing: $root" >&2
            exit 1
        fi
        if find "$root" -type l -print -quit | grep -q .; then
            echo "Installation incomplete: deployed Python source tree contains a symlink: $root" >&2
            exit 1
        fi
        while IFS= read -r -d "" source; do
            python -c "import sys; from pathlib import Path; p=Path(sys.argv[1]); compile(p.read_text(encoding=\"utf-8\"), str(p), \"exec\")" "$source"
            count=$((count + 1))
        done < <(find "$root" -type f -name "*.py" -print0)
    done
    if (( count == 0 )); then
        echo "Installation incomplete: no deployed Python modules were found." >&2
        exit 1
    fi
    printf "PASS: compiled %s deployed Python modules without writing bytecode.\n" "$count"
' _ "$HOME"
run_phase "Verify deployed Waybar JSON configuration" python -c \
    'import json,sys; json.load(open(sys.argv[1], encoding="utf-8"))' \
    "$CONFIG_HOME/waybar/config.jsonc"
run_phase "Verify deployed Waybar stylesheet is non-empty" test -s "$CONFIG_HOME/waybar/style.css"

INSTALL_PHASE="installation complete"
echo
echo "Ouroboros installation completed and the required session assets were verified."
echo "Settings, keybindings, all applications, Wallpapers, Power Menu, Control Center, audio/network integrations and SDDM customization are included in this install."
echo "On first Hyprland login, an existing Wallpapers Sun folder on the SSD is selected automatically when found; otherwise choose a local folder in Wallpapers."
echo "All eligible supported data filesystems detected during installation have been configured for persistent mounting; unavailable, unsupported, system and boot volumes are skipped."
echo "Reboot when convenient to start the configured graphical session."
echo "No reboot was initiated."
