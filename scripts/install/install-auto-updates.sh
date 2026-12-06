#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
MODE="${1:---dry-run}"
SCRIPT_SOURCE="$ROOT/scripts/maintenance/automatic-updates.py"
SERVICE_SOURCE="$ROOT/systemd/ouroboros-auto-update.service"
TIMER_SOURCE="$ROOT/systemd/ouroboros-auto-update.timer"
SCRIPT_TARGET="/usr/lib/ouroboros/automatic-updates.py"
UNIT_DIR="/usr/lib/systemd/system"

if [[ "$MODE" != "--dry-run" && "$MODE" != "--apply" ]]; then
    echo "Usage: $0 [--dry-run|--apply]" >&2
    exit 2
fi

for source in "$SCRIPT_SOURCE" "$SERVICE_SOURCE" "$TIMER_SOURCE"; do
    if [[ ! -f "$source" || -L "$source" ]]; then
        echo "Refusing: automatic-update source is missing or unsafe: $source" >&2
        exit 3
    fi
done

if [[ "$MODE" == "--dry-run" ]]; then
    echo "PLAN ONLY — install the root-owned Ouroboros automatic updater and daily system timer."
    echo "  Python updater: $SCRIPT_TARGET"
    echo "  Service: $UNIT_DIR/ouroboros-auto-update.service"
    echo "  Timer: $UNIT_DIR/ouroboros-auto-update.timer"
    echo "The system timer updates Arch packages and each system Flatpak ref without prompts."
    echo "The user timer updates each user Flatpak ref after boot/login."
    echo "Failed Flatpak refs are isolated and retried at the next scheduled run."
    echo "No automatic reboot is performed."
    exit 0
fi

if [[ $EUID -ne 0 ]]; then
    echo "Refusing: run --apply with sudo." >&2
    exit 4
fi
if [[ ! -r /etc/os-release ]] || ! grep -qE '^ID=arch$' /etc/os-release; then
    echo "Refusing: automatic updates are supported only on Arch Linux." >&2
    exit 4
fi

desktop_uid="${SUDO_UID:-}"
if [[ ! "$desktop_uid" =~ ^[1-9][0-9]*$ ]]; then
    echo "Refusing: SUDO_UID must identify the normal desktop user who launched Ouroboros." >&2
    exit 6
fi
desktop_user="$(getent passwd "$desktop_uid" | cut -d: -f1)"
desktop_home="$(getent passwd "$desktop_uid" | cut -d: -f6)"
if [[ -z "$desktop_user" || "$desktop_user" == root || "$desktop_home" != /* || ! -d "$desktop_home" || -L "$desktop_home" ]]; then
    echo "Refusing: the invoking desktop account or its home directory is unavailable or unsafe." >&2
    exit 6
fi

for command_name in install systemctl loginctl runuser getent; do
    command -v "$command_name" >/dev/null 2>&1 || {
        echo "Refusing: required command is unavailable: $command_name" >&2
        exit 6
    }
done

for target in \
    "$SCRIPT_TARGET" \
    "$UNIT_DIR/ouroboros-auto-update.service" \
    "$UNIT_DIR/ouroboros-auto-update.timer"; do
    if [[ -L "$target" || ( -e "$target" && ! -f "$target" ) ]]; then
        echo "Refusing: existing automatic-update target is unsafe: $target" >&2
        exit 5
    fi
done

for user_path in \
    "$desktop_home/.local" \
    "$desktop_home/.local/share" \
    "$desktop_home/.local/share/flatpak" \
    "$desktop_home/.local/state" \
    "$desktop_home/.cache" \
    "$desktop_home/.cache/flatpak"; do
    if [[ -L "$user_path" || ( -e "$user_path" && ! -d "$user_path" ) ]]; then
        echo "Refusing: a user automatic-update directory is unsafe: $user_path" >&2
        exit 6
    fi
done

install -d -o root -g root -m 0755 \
    /usr/lib/ouroboros \
    "$UNIT_DIR" \
    /var/lib/ouroboros \
    /var/lib/ouroboros/automatic-updates
install -d -o root -g root -m 0700 /var/cache/flatpak
runuser -u "$desktop_user" -- /usr/bin/mkdir -p \
    "$desktop_home/.local/share/flatpak" \
    "$desktop_home/.local/state" \
    "$desktop_home/.cache/flatpak"

install -o root -g root -m 0755 "$SCRIPT_SOURCE" "$SCRIPT_TARGET"
install -o root -g root -m 0644 "$SERVICE_SOURCE" "$UNIT_DIR/ouroboros-auto-update.service"
install -o root -g root -m 0644 "$TIMER_SOURCE" "$UNIT_DIR/ouroboros-auto-update.timer"
chown root:root /var/lib/ouroboros /var/lib/ouroboros/automatic-updates
chmod 0755 /var/lib/ouroboros /var/lib/ouroboros/automatic-updates

# Linger starts the desktop user's manager at boot, so the user Flatpak timer
# does not depend on opening Settings or a terminal after each reboot.
loginctl enable-linger "$desktop_user"
systemctl daemon-reload
systemctl enable --now ouroboros-auto-update.timer
systemctl is-enabled --quiet ouroboros-auto-update.timer
systemctl is-active --quiet ouroboros-auto-update.timer

echo "Ouroboros unattended Arch and system Flatpak updates are scheduled."
echo "The user Flatpak timer is enabled by the normal-user Settings deployment."
echo "No reboot will be triggered automatically."
