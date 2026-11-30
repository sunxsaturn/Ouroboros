#!/usr/bin/env bash
# Root-run bootstrap for a clean Arch installation.
# Installs prerequisites, clones the fixed project branch into the desktop user's
# home directory, then starts the normal-user installer without touching /root.
set -Eeuo pipefail

readonly DESKTOP_USER="sunxsaturn"
readonly BRANCH="m1/native-first-acceptance-alpha.60-stack"
readonly REPOSITORY="https://github.com/sunxsaturn/arch-hyprland-desktop.git"

fail() {
    printf 'Bootstrap refused: %s\n' "$*" >&2
    exit 1
}

if (( EUID != 0 )); then
    fail "run this bootstrap as root from the Arch console."
fi

command -v pacman >/dev/null 2>&1 || fail "pacman was not found; this is not an Arch installation."
command -v getent >/dev/null 2>&1 || fail "getent is required."
command -v runuser >/dev/null 2>&1 || fail "runuser is required."

passwd_entry="$(getent passwd "$DESKTOP_USER")" || fail "the normal user '$DESKTOP_USER' does not exist. Create that account during Arch installation first."
IFS=: read -r _ _ uid gid _ user_home user_shell <<< "$passwd_entry"
[[ "$uid" -ne 0 ]] || fail "the desktop account must not be root."
[[ "$user_home" == /home/* ]] || fail "the desktop account home must be under /home."
[[ -d "$user_home" ]] || fail "the desktop user's home directory does not exist."

readonly PROJECT_DIR="$user_home/arch-hyprland-desktop"
[[ ! -e "$PROJECT_DIR" ]] || fail "$PROJECT_DIR already exists. Move it aside before running the bootstrap again."

pacman -S --needed git python
git clone --depth=1 --single-branch --branch "$BRANCH" "$REPOSITORY" "$PROJECT_DIR"
chown -R "$uid:$gid" "$PROJECT_DIR"

printf '\nStarting the installer as %s (not root).\n' "$DESKTOP_USER"
runuser -u "$DESKTOP_USER" -- env HOME="$user_home" bash "$PROJECT_DIR/install.sh" --apply
