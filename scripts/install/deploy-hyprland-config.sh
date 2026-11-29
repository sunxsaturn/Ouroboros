#!/usr/bin/env bash
# Deploy only the tested Hyprland Lua config to the current user's config directory.
# Defaults to a plan-only dry run. Never runs as root or writes under /mnt/storage.
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
SOURCE_FILE="$ROOT/config/hyprland/hyprland.lua"

if (( $# > 1 )); then
    echo "Usage: bash scripts/install/deploy-hyprland-config.sh [--dry-run|--apply]" >&2
    exit 2
fi

MODE="${1:---dry-run}"
if [[ "$MODE" != "--dry-run" && "$MODE" != "--apply" ]]; then
    echo "Usage: bash scripts/install/deploy-hyprland-config.sh [--dry-run|--apply]" >&2
    exit 2
fi

if [[ ! -f "$SOURCE_FILE" || ! -r "$SOURCE_FILE" ]]; then
    echo "Missing or unreadable source config: $SOURCE_FILE" >&2
    exit 2
fi

if [[ -n "${XDG_CONFIG_HOME:-}" ]]; then
    CONFIG_HOME="$XDG_CONFIG_HOME"
else
    CONFIG_HOME="${HOME:?HOME must be set}/.config"
fi

if [[ "$CONFIG_HOME" != /* ]]; then
    echo "Refusing: XDG_CONFIG_HOME must be an absolute path." >&2
    exit 4
fi

DEST_DIR="$CONFIG_HOME/hypr"
DEST_FILE="$DEST_DIR/hyprland.lua"
RESOLVED_DEST_DIR="$(realpath -m -- "$DEST_DIR")"

case "$RESOLVED_DEST_DIR" in
    /mnt/storage|/mnt/storage/*)
        echo "Refusing: the protected /mnt/storage path must never be modified." >&2
        exit 4
        ;;
esac

if [[ "$MODE" == "--dry-run" ]]; then
    echo "PLAN ONLY — no files or directories will be changed."
    printf 'Source:      %s\n' "$SOURCE_FILE"
    printf 'Destination: %s\n' "$DEST_FILE"
    if [[ -e "$DEST_FILE" || -L "$DEST_FILE" ]]; then
        echo "An existing destination would be backed up before replacement."
    else
        echo "The destination file would be created."
    fi
    exit 0
fi

if (( EUID == 0 )); then
    echo "Refusing: run this user-configuration tool as your normal desktop user, never with sudo." >&2
    exit 3
fi

if [[ ! -r /etc/os-release ]]; then
    echo "Refusing: cannot identify the operating system." >&2
    exit 3
fi
# shellcheck disable=SC1091
. /etc/os-release
if [[ "${ID:-}" != "arch" ]]; then
    echo "Refusing: --apply is supported only on Arch Linux." >&2
    exit 3
fi
if ! command -v pacman >/dev/null 2>&1 || ! pacman -Qq hyprland >/dev/null 2>&1; then
    echo "Refusing: the Hyprland package must already be installed." >&2
    exit 3
fi

if [[ -L "$DEST_DIR" ]]; then
    echo "Refusing: the Hyprland config directory is a symlink; inspect it manually." >&2
    exit 4
fi
if [[ -L "$DEST_FILE" ]]; then
    echo "Refusing: the destination config is a symlink; inspect it manually." >&2
    exit 4
fi
if [[ -e "$DEST_FILE" && ! -f "$DEST_FILE" ]]; then
    echo "Refusing: the destination exists but is not a regular file." >&2
    exit 4
fi

mkdir -p -- "$DEST_DIR"
TMP_FILE="$(mktemp "$DEST_DIR/.hyprland.lua.tmp.XXXXXX")"
trap 'rm -f -- "${TMP_FILE:-}"' EXIT
install -m 0644 -- "$SOURCE_FILE" "$TMP_FILE"

if [[ -f "$DEST_FILE" ]]; then
    STAMP="$(date +%Y%m%d-%H%M%S)"
    BACKUP_FILE="$DEST_FILE.backup.$STAMP"
    SUFFIX=0
    while [[ -e "$BACKUP_FILE" || -L "$BACKUP_FILE" ]]; do
        ((SUFFIX += 1))
        BACKUP_FILE="$DEST_FILE.backup.$STAMP.$SUFFIX"
    done
    cp -a -- "$DEST_FILE" "$BACKUP_FILE"
    printf 'Backup: %s\n' "$BACKUP_FILE"
fi

mv -f -- "$TMP_FILE" "$DEST_FILE"
TMP_FILE=""
trap - EXIT

printf 'Installed: %s\n' "$DEST_FILE"
echo "No services, boot settings, disks, mounts or other config files were changed."
echo "Reload Hyprland from its graphical session with: hyprctl reload"
