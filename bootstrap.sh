#!/usr/bin/env bash
# Root-run bootstrap. Never overwrites an existing non-Git or modified checkout.
set -Eeuo pipefail

readonly DESKTOP_USER="sunxsaturn"
readonly BRANCH="m1/native-first-acceptance-alpha.60-stack"
readonly REPOSITORY="https://github.com/sunxsaturn/arch-hyprland-desktop.git"

fail() { printf 'Bootstrap refused: %s\n' "$*" >&2; exit 1; }
canonical_remote() {
    local value="$1"
    value="${value#https://github.com/}"
    value="${value#http://github.com/}"
    value="${value#git@github.com:}"
    value="${value#ssh://git@github.com/}"
    value="${value%.git}"
    value="${value%/}"
    printf '%s' "$value"
}
expected_remote="$(canonical_remote "$REPOSITORY")"
valid_checkout() {
    local directory="$1" remote
    [[ -d "$directory/.git" ]] || return 1
    remote="$(git -C "$directory" remote get-url origin 2>/dev/null || true)"
    [[ -n "$remote" ]] || return 1
    [[ "$(canonical_remote "$remote")" == "$expected_remote" ]] || return 1
    [[ -z "$(git -C "$directory" status --porcelain 2>/dev/null || true)" ]]
}

(( EUID == 0 )) || fail "run this bootstrap as root from the Arch console."
[[ -r /dev/tty && -w /dev/tty ]] || fail "an interactive TTY is required for installation confirmation."
command -v pacman >/dev/null 2>&1 || fail "pacman was not found; this is not an Arch installation."
command -v getent >/dev/null 2>&1 || fail "getent is required."
command -v runuser >/dev/null 2>&1 || fail "runuser is required."

passwd_entry="$(getent passwd "$DESKTOP_USER")" || fail "the normal user '$DESKTOP_USER' does not exist. Create that account during Arch installation first."
IFS=: read -r _ _ uid gid _ user_home user_shell <<< "$passwd_entry"
[[ "$uid" -ne 0 ]] || fail "the desktop account must not be root."
[[ "$user_home" == /home/* && -d "$user_home" ]] || fail "the desktop user's home directory must exist under /home."

readonly PROJECT_DIR="$user_home/arch-hyprland-desktop"
WORK_DIR="$PROJECT_DIR"
pacman -S --needed git python

if [[ -e "$PROJECT_DIR" ]] && valid_checkout "$PROJECT_DIR"; then
    WORK_DIR="$PROJECT_DIR"
    printf 'Reusing the verified checkout at %s.\n' "$WORK_DIR"
else
    # Preserve every pre-existing folder. Select the first free installer path,
    # or reuse an already-clean checkout of this exact repository.
    candidates=(
        "$PROJECT_DIR-bootstrap-install"
        "$PROJECT_DIR-installer"
        "$PROJECT_DIR-installer-2"
        "$PROJECT_DIR-installer-3"
        "$PROJECT_DIR-installer-4"
    )
    WORK_DIR=""
    for candidate in "${candidates[@]}"; do
        if [[ ! -e "$candidate" ]]; then
            WORK_DIR="$candidate"
            break
        fi
        if valid_checkout "$candidate"; then
            WORK_DIR="$candidate"
            break
        fi
    done
    [[ -n "$WORK_DIR" ]] || fail "all safe installer folders are occupied. No existing folder was changed."
    printf 'Preserving existing folders. Using %s.\n' "$WORK_DIR"
fi

if [[ -e "$WORK_DIR" ]]; then
    valid_checkout "$WORK_DIR" || fail "the selected installer folder is not a clean checkout; no existing folder was changed."
    git -C "$WORK_DIR" fetch --depth=1 origin "$BRANCH"
    git -C "$WORK_DIR" checkout -B "$BRANCH" FETCH_HEAD
else
    git clone --depth=1 --single-branch --branch "$BRANCH" "$REPOSITORY" "$WORK_DIR"
fi

chown -R "$uid:$gid" "$WORK_DIR"
printf '\nStarting the installer as %s (not root).\n' "$DESKTOP_USER"
# curl | bash uses the pipe as stdin; explicitly reconnect the installer to the real TTY.
runuser -u "$DESKTOP_USER" -- env HOME="$user_home" bash "$WORK_DIR/install.sh" --apply </dev/tty
