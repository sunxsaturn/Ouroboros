#!/usr/bin/env bash
# Installs only the curated package manifest. No disk or service operations.
set -euo pipefail
PATH=/usr/bin:/bin
export PATH

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
MANIFEST="$ROOT/manifests/base.txt"
MODE="${1:---dry-run}"

if [[ ! -f "$MANIFEST" ]]; then echo "Missing package manifest: $MANIFEST" >&2; exit 2; fi
if [[ "$MODE" != "--dry-run" && "$MODE" != "--apply" ]]; then
    echo "Usage: $0 [--dry-run|--apply]" >&2
    exit 2
fi

mapfile -t PACKAGES < <(sed 's/#.*//' "$MANIFEST" | awk 'NF { print $1 }')
if (( ${#PACKAGES[@]} == 0 )); then echo 'Package manifest is empty.' >&2; exit 2; fi

if [[ "$MODE" == "--dry-run" ]]; then
    echo 'PLAN ONLY — no packages will be installed or Pacman configuration changed.'
    echo 'Apply phase automatically disables enabled Arch testing repositories and preserves a .ouroboros-backup copy of each changed config file.'
    printf 'Target packages (%d):\n' "${#PACKAGES[@]}"
    printf '  %s\n' "${PACKAGES[@]}"
    echo 'Apply only on a newly installed Arch system with: sudo bash scripts/install/install-base.sh --apply'
    exit 0
fi

if [[ ! -r /etc/os-release ]] || ! grep -qE '^ID=arch$' /etc/os-release; then
    echo 'Refusing: --apply is allowed only on Arch Linux.' >&2
    exit 3
fi
if (( EUID != 0 )); then
    echo 'Refusing: run --apply with sudo on the intended Arch installation.' >&2
    exit 3
fi
if ! command -v pacman >/dev/null 2>&1 || ! command -v pacman-conf >/dev/null 2>&1 || ! command -v python3 >/dev/null 2>&1; then
    echo 'Refusing: pacman and pacman-conf are required to verify official package sources.' >&2
    exit 3
fi

python3 "$ROOT/scripts/install/disable_testing_repositories.py" || exit $?

REPOSITORY_OUTPUT="$(pacman-conf --repo-list 2>/dev/null)" || {
    echo 'Refusing: configured Pacman repositories could not be inspected.' >&2
    exit 4
}
mapfile -t REPOSITORIES <<< "$REPOSITORY_OUTPUT"
if (( ${#REPOSITORIES[@]} == 0 )); then
    echo 'Refusing: no Pacman repositories are configured.' >&2
    exit 4
fi
HAS_CORE=0
HAS_EXTRA=0
for repository in "${REPOSITORIES[@]}"; do
    case "$repository" in
        core) HAS_CORE=1 ;;
        extra) HAS_EXTRA=1 ;;
        multilib) ;;
        *-testing|testing)
            echo "Refusing: Arch testing repository remained enabled after automatic disablement: $repository" >&2
            exit 4
            ;;
        *)
            echo "Refusing: unapproved Pacman repository is enabled: $repository" >&2
            exit 4
            ;;
    esac
done
if (( HAS_CORE == 0 || HAS_EXTRA == 0 )); then
    echo 'Refusing: official [core] and [extra] repositories must both be enabled.' >&2
    exit 4
fi

FOREIGN_OUTPUT=""
if FOREIGN_OUTPUT="$(pacman -Qm 2>/dev/null)"; then
    :
else
    FOREIGN_STATUS=$?
    if (( FOREIGN_STATUS != 1 )) || [[ -n "$FOREIGN_OUTPUT" ]]; then
        echo 'Refusing: foreign-package provenance could not be verified.' >&2
        exit 4
    fi
fi
declare -a PACMAN_TARGETS=()
for package in "${PACKAGES[@]}"; do
    if awk -v name="$package" '$1 == name { found=1 } END { exit !found }' <<< "$FOREIGN_OUTPUT"; then
        echo "Refusing: base package target is installed as a foreign package: $package" >&2
        exit 4
    fi
    official_target=""
    for repository in core extra multilib; do
        if pacman -Si "$repository/$package" >/dev/null 2>&1; then
            official_target="$repository/$package"
            break
        fi
    done
    if [[ -z "$official_target" ]]; then
        echo "Refusing: base package is unavailable from the official core/extra/multilib repositories: $package" >&2
        exit 4
    fi
    PACMAN_TARGETS+=("$official_target")
done

printf 'This will run a non-interactive system upgrade and install %d explicitly qualified official-repository packages.\n' "${#PACMAN_TARGETS[@]}"
echo 'This base-package phase does not partition or format disks. The unified installer handles eligible data-volume mounts in its separate storage stage.'
pacman -Syu --needed --noconfirm "${PACMAN_TARGETS[@]}"
