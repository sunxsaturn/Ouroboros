#!/usr/bin/env bash
# Root-run bootstrap. Never overwrites an existing non-Git or modified checkout.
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
[[ "$user_home" == /home/* && -d "$user_home" ]] || fail "the desktop user's home directory must exist under /home."

readonly PROJECT_DIR="$user_home/arch-hyprland-desktop"
WORK_DIR="$PROJECT_DIR"

# Bootstrap prerequisites must also use stable repositories. Keep the temporary
# config beside /etc/pacman.conf so relative Include paths retain their meaning.
bootstrap_config="$(mktemp /etc/pacman.conf.arch-hyprland-desktop.XXXXXX)"
trap 'rm -f -- "$bootstrap_config"' EXIT
awk '
    /^[[:space:]]*\\[[^]]+\\][[:space:]]*([#].*)?$/ {
        section=$0
        gsub(/^[[:space:]]*\\[/, "", section)
        gsub(/\\].*$/, "", section)
    }
    section ~ /^(core|extra|multilib)-testing$/ && $0 !~ /^[[:space:]]*#/ {
        print "# " $0
        next
    }
    { print }
' /etc/pacman.conf > "$bootstrap_config"
pacman --config "$bootstrap_config" -S --needed git python
rm -f -- "$bootstrap_config"
trap - EXIT

if [[ -e "$PROJECT_DIR" ]]; then
    if [[ -d "$PROJECT_DIR/.git" ]] &&
       [[ "$(git -C "$PROJECT_DIR" remote get-url origin 2>/dev/null || true)" == "$REPOSITORY" ]] &&
       [[ -z "$(git -C "$PROJECT_DIR" status --porcelain 2>/dev/null || true)" ]]; then
        printf 'Reusing the verified checkout at %s.\n' "$PROJECT_DIR"
        git -C "$PROJECT_DIR" fetch --depth=1 origin "$BRANCH"
        git -C "$PROJECT_DIR" checkout -B "$BRANCH" FETCH_HEAD
    else
        WORK_DIR="$PROJECT_DIR-bootstrap"
        printf 'Preserving the existing folder. Using a separate installer checkout at %s.\n' "$WORK_DIR"
        if [[ -e "$WORK_DIR" ]]; then
            [[ -d "$WORK_DIR/.git" ]] || fail "$WORK_DIR already exists and is not a Git checkout. Both existing folders were left untouched."
            [[ "$(git -C "$WORK_DIR" remote get-url origin 2>/dev/null || true)" == "$REPOSITORY" ]] || fail "$WORK_DIR is not linked to the expected repository. Both existing folders were left untouched."
            [[ -z "$(git -C "$WORK_DIR" status --porcelain 2>/dev/null || true)" ]] || fail "$WORK_DIR has local changes. Both existing folders were left untouched."
            git -C "$WORK_DIR" fetch --depth=1 origin "$BRANCH"
            git -C "$WORK_DIR" checkout -B "$BRANCH" FETCH_HEAD
        else
            git clone --depth=1 --single-branch --branch "$BRANCH" "$REPOSITORY" "$WORK_DIR"
        fi
    fi
else
    git clone --depth=1 --single-branch --branch "$BRANCH" "$REPOSITORY" "$WORK_DIR"
fi

python "$WORK_DIR/scripts/install/disable-testing-repositories.py" --apply\n\nchown -R "$uid:$gid" "$WORK_DIR"

printf '\nStarting the installer as %s (not root).\n' "$DESKTOP_USER"
runuser -u "$DESKTOP_USER" -- env HOME="$user_home" bash "$WORK_DIR/install.sh" --apply
