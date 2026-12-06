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
    echo "User Flatpak refs are updated by the session-scoped user timer."
    echo "Failed refs are isolated and retried at the next scheduled run. No automatic reboot is performed."
    exit 0
fi

[[ $EUID -eq 0 ]] || {
    echo "Refusing: run --apply with sudo." >&2
    exit 4
}
[[ -r /etc/os-release ]] && grep -qE '^ID=archfor target in \
    "$SCRIPT_TARGET" \
    "$UNIT_DIR/ouroboros-auto-update.service" \
    "$UNIT_DIR/ouroboros-auto-update.timer"; do
    if [[ -L "$target" || ( -e "$target" && ! -f "$target" ) ]]; then
        echo "Refusing: existing automatic-update target is unsafe: $target" >&2
        exit 5
    fi
done

desktop_user="$(getent passwd "$desktop_uid" | cut -d: -f1)"
[[ -n "$desktop_user" ]] || {
    echo "Refusing: could not resolve the invoking desktop user." >&2
    exit 6
}
install -d -o root -g root -m 0755 /usr/lib/ouroboros "$UNIT_DIR" /var/lib/ouroboros/automatic-updates
install -d -o root -g root -m 0700 /root/.cache/flatpak
desktop_home="$(getent passwd "$desktop_uid" | cut -d: -f6)"
[[ "$desktop_home" = /* && -d "$desktop_home" && ! -L "$desktop_home" ]] || {
    echo "Refusing: the desktop user's home directory is unsafe or unavailable." >&2
    exit 6
}
command -v runuser >/dev/null 2>&1 && command -v loginctl >/dev/null 2>&1 || {
    echo "Refusing: runuser and loginctl are required for unattended user updates." >&2
    exit 6
}
for user_path in "$desktop_home/.local" "$desktop_home/.local/share" "$desktop_home/.local/share/flatpak" "$desktop_home/.local/state"; do
    [[ ! -L "$user_path" ]] || {
        echo "Refusing: a user update directory is a symlink: $user_path" >&2
        exit 6
    }
done
runuser -u "$desktop_user" -- /usr/bin/mkdir -p \
    "$desktop_home/.local/share/flatpak" "$desktop_home/.local/state" "$desktop_home/.cache/flatpak"
loginctl enable-linger "$desktop_user"
install -o root -g root -m 0755 "$SCRIPT_SOURCE" "$SCRIPT_TARGET"
install -o root -g root -m 0644 "$SERVICE_SOURCE" "$UNIT_DIR/ouroboros-auto-update.service"
install -o root -g root -m 0644 "$TIMER_SOURCE" "$UNIT_DIR/ouroboros-auto-update.timer"
chmod 0755 /var/lib/ouroboros/automatic-updates
chown root:root /var/lib/ouroboros/automatic-updates
systemctl daemon-reload
systemctl enable --now ouroboros-auto-update.timer
systemctl is-enabled --quiet ouroboros-auto-update.timer
echo "Ouroboros automatic Arch and system Flatpak updates are scheduled."
 /etc/os-release || {
    echo "Refusing: automatic updates are supported only on Arch Linux." >&2
    exit 4
}

desktop_uid="${SUDO_UID:-}"
if [[ ! "$desktop_uid" =~ ^[1-9][0-9]*$ ]]; then
    echo "Refusing: SUDO_UID must identify the normal desktop user who launched Ouroboros." >&2
    exit 6
fi
for target in     "$SCRIPT_TARGET"     "$UNIT_DIR/ouroboros-auto-update.service"     "$UNIT_DIR/ouroboros-auto-update.timer"; do
    if [[ -L "$target" || ( -e "$target" && ! -f "$target" ) ]]; then
        echo "Refusing: existing automatic-update target is unsafe: $target" >&2
        exit 5
    fi
done

desktop_user="$(getent passwd "$desktop_uid" | cut -d: -f1)"
[[ -n "$desktop_user" ]] || {
    echo "Refusing: could not resolve the invoking desktop user." >&2
    exit 6
}
install -d -o root -g root -m 0755 /usr/lib/ouroboros "$UNIT_DIR" /var/lib/ouroboros/automatic-updates
install -d -o root -g root -m 0700 /root/.cache/flatpak
desktop_home="$(getent passwd "$desktop_uid" | cut -d: -f6)"
[[ "$desktop_home" = /* && -d "$desktop_home" && ! -L "$desktop_home" ]] || {
    echo "Refusing: the desktop user's home directory is unsafe or unavailable." >&2
    exit 6
}
command -v runuser >/dev/null 2>&1 && command -v loginctl >/dev/null 2>&1 || {
    echo "Refusing: runuser and loginctl are required for unattended user updates." >&2
    exit 6
}
for user_path in "$desktop_home/.local" "$desktop_home/.local/share" "$desktop_home/.local/share/flatpak" "$desktop_home/.local/state"; do
    [[ ! -L "$user_path" ]] || {
        echo "Refusing: a user update directory is a symlink: $user_path" >&2
        exit 6
    }
done
runuser -u "$desktop_user" -- /usr/bin/mkdir -p \
    "$desktop_home/.local/share/flatpak" "$desktop_home/.local/state" "$desktop_home/.cache/flatpak"
install -d -o root -g root -m 0700 /root/.cache/flatpak
loginctl enable-linger "$desktop_user"
install -o root -g root -m 0755 "$SCRIPT_SOURCE" "$SCRIPT_TARGET"
install -o root -g root -m 0644 "$SERVICE_SOURCE" "$UNIT_DIR/ouroboros-auto-update.service"
install -o root -g root -m 0644 "$TIMER_SOURCE" "$UNIT_DIR/ouroboros-auto-update.timer"
chmod 0755 /var/lib/ouroboros/automatic-updates
chown root:root /var/lib/ouroboros/automatic-updates
systemctl daemon-reload
systemctl enable --now ouroboros-auto-update.timer
systemctl is-enabled --quiet ouroboros-auto-update.timer
echo "Ouroboros automatic Arch and system Flatpak updates are scheduled."
