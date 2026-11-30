#!/usr/bin/env bash
# Root-run bootstrap for a clean or partially installed Arch workstation.
# Reuses a valid existing checkout and safely fast-forwards it before resuming.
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

pacman -S --needed git python

if [[ -e "$PROJECT_DIR" ]]; then
    [[ -d "$PROJECT_DIR/.git" ]] || fail "$PROJECT_DIR exists but is not a Git checkout. It was left untouched."
    current_origin="$(git -C "$PROJECT_DIR" remote get-url origin 2>/dev/null)" || fail "the existing checkout has no origin remote. It was left untouched."
    [[ "$current_origin" == "$REPOSITORY" ]] || fail "the existing checkout points to '$current_origin', not the expected project. It was left untouched."
    [[ -z "$(git -C "$PROJECT_DIR" status --porcelain)" ]] || fail "the existing checkout has local changes. They were left untouched; preserve or commit them before retrying."
    printf 'Reusing existing checkout at %s and updating it safely.\n' "$PROJECT_DIR"
    git -C "$PROJECT_DIR" fetch --depth=1 origin "$BRANCH"
    git -C "$PROJECT_DIR" checkout -B "$BRANCH" FETCH_HEAD
else
    git clone --depth=1 --single-branch --branch "$BRANCH" "$REPOSITORY" "$PROJECT_DIR"
fi

chown -R "$uid:$gid" "$PROJECT_DIR"

printf '\nStarting or resuming the installer as %s (not root).\n' "$DESKTOP_USER"
runuser -u "$DESKTOP_USER" -- env HOME="$user_home" bash "$PROJECT_DIR/install.sh" --apply
