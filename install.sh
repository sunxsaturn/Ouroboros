#!/usr/bin/env bash
# Canonical one-command install.sh launcher for the fixed Arch Hyprland workstation.
# Run as the normal desktop user; sudo is used only for privileged operations.
# Existing project folders are never reused, inspected, overwritten or removed.
set -Eeuo pipefail

readonly BRANCH="m1/native-first-acceptance-alpha.60-stack"
readonly REPOSITORY="https://github.com/sunxsaturn/arch-hyprland-desktop.git"

fail() { printf '\nINSTALLER STOPPED: %s\n' "$*" >&2; exit 1; }

(( EUID != 0 )) || fail "Do not run this command as root. Run it as your normal desktop user; sudo will be requested when needed."
[[ -r /dev/tty && -w /dev/tty ]] || fail "An interactive terminal is required."
command -v pacman >/dev/null 2>&1 || fail "This is not an Arch Linux environment (pacman missing)."
command -v sudo >/dev/null 2>&1 || fail "sudo is required for privileged installation steps."
command -v getent >/dev/null 2>&1 || fail "getent is required."
command -v id >/dev/null 2>&1 || fail "id is required."

current_uid="$(id -u)"
current_user="$(id -un)"
passwd_entry="$(getent passwd "$current_user")" || fail "Could not resolve the current user account."
IFS=: read -r _ _ account_uid _ _ user_home _ <<< "$passwd_entry"
[[ "$account_uid" == "$current_uid" && "$user_home" == /home/* && -d "$user_home" && -w "$user_home" ]] || fail "Run as a normal desktop user with a writable home directory under /home."

printf '\n[1/3] Authorizing the required official Arch package operation...\n'
sudo -v </dev/tty
sudo pacman -S --needed git python </dev/tty

printf '\n[2/3] Downloading a fresh installer checkout...\n'
WORK_DIR="$(mktemp -d "$user_home/.arch-hyprland-desktop-installer.XXXXXX")"
if ! git clone --depth=1 --single-branch --branch "$BRANCH" "$REPOSITORY" "$WORK_DIR"; then
    fail "The installer could not be downloaded. Your existing files were not changed."
fi

[[ -f "$WORK_DIR/install.sh" && -f "$WORK_DIR/manifests/applications.toml" ]] || fail "The downloaded installer is incomplete."

printf '\n[3/3] Starting the complete fixed workstation installation...\n'
printf 'The application list shown first is a preflight report, not the installation result.\n'
printf 'Confirm once at the installer prompt to begin the complete installation.\n'
if ! bash "$WORK_DIR/install.sh" --apply </dev/tty; then
    fail "Installation did not complete. The downloaded project is preserved at: $WORK_DIR"
fi

printf '\nINSTALLATION FINISHED.\n'
printf 'Installer source preserved at: %s\n' "$WORK_DIR"
printf 'Reboot when convenient; no automatic reboot was performed.\n'
