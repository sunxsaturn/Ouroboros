#!/usr/bin/env bash
# Reliable one-command bootstrap for the fixed Arch Hyprland workstation.
# Existing project folders are never reused, inspected, overwritten or removed.
set -Eeuo pipefail

readonly DESKTOP_USER="sunxsaturn"
readonly BRANCH="m1/native-first-acceptance-alpha.60-stack"
readonly REPOSITORY="https://github.com/sunxsaturn/arch-hyprland-desktop.git"

fail() { printf '\nINSTALLER STOPPED: %s\n' "$*" >&2; exit 1; }

(( EUID == 0 )) || fail "Open the Arch TTY as root and run the one-line bootstrap command."
[[ -r /dev/tty && -w /dev/tty ]] || fail "An interactive TTY is required."
command -v pacman >/dev/null 2>&1 || fail "This is not an Arch Linux environment (pacman missing)."
command -v getent >/dev/null 2>&1 || fail "getent is required."
command -v runuser >/dev/null 2>&1 || fail "runuser is required."

passwd_entry="$(getent passwd "$DESKTOP_USER")" || fail "The account '$DESKTOP_USER' must exist before installation."
IFS=: read -r _ _ uid gid _ user_home _ <<< "$passwd_entry"
[[ "$uid" -ne 0 && "$user_home" == /home/* && -d "$user_home" ]] || fail "The desktop account must be a normal user with an existing /home directory."

printf '\n[1/3] Preparing official Arch prerequisites...\n'
pacman -S --needed --noconfirm git python

printf '\n[2/3] Downloading a fresh installer checkout...\n'
WORK_DIR="$(mktemp -d "$user_home/.arch-hyprland-desktop-installer.XXXXXX")"
chown "$uid:$gid" "$WORK_DIR"
if ! git clone --depth=1 --single-branch --branch "$BRANCH" "$REPOSITORY" "$WORK_DIR"; then
    fail "The installer could not be downloaded. Your existing files were not changed."
fi
chown -R "$uid:$gid" "$WORK_DIR"

[[ -f "$WORK_DIR/install.sh" && -f "$WORK_DIR/manifests/applications.toml" ]] || fail "The downloaded installer is incomplete."

printf '\n[3/3] Starting the complete fixed workstation installation...\n'
printf 'The application list shown first is a preflight report, not the installation result.\n'
printf 'Confirm once at the installer prompt to begin the complete installation.\n'
if ! runuser -u "$DESKTOP_USER" -- env HOME="$user_home" bash "$WORK_DIR/install.sh" --apply </dev/tty; then
    fail "Installation did not complete. The downloaded project is preserved at: $WORK_DIR"
fi

printf '\nINSTALLATION FINISHED.\n'
printf 'Installer source preserved at: %s\n' "$WORK_DIR"
printf 'Reboot when convenient; no automatic reboot was performed.\n'
