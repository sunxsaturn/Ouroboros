#!/usr/bin/env bash
# Installs only the curated package manifest. No disk or service operations.
set -euo pipefail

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
    echo 'PLAN ONLY — no packages will be installed.'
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
if ! command -v pacman >/dev/null 2>&1; then echo 'Refusing: pacman not found.' >&2; exit 3; fi

printf 'This will run an interactive system upgrade and install %d official-repository packages.\n' "${#PACKAGES[@]}"
echo 'It will not partition, format, mount disks, edit fstab, enable services, or modify /mnt/storage.'
pacman -Syu --needed "${PACKAGES[@]}"
