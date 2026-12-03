#!/usr/bin/env bash
# Discover all eligible data filesystems and persist them in /etc/fstab.
# Arch-owned root/boot mounts and swap are excluded; no filesystem is formatted.
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
MODE="${1:---dry-run}"

if [[ "$MODE" != "--dry-run" && "$MODE" != "--apply" ]] || (( $# > 1 )); then
    echo "Usage: $0 [--dry-run|--apply]" >&2
    exit 2
fi

exec python3 "$ROOT/scripts/install/discover-data-disks.py" "$MODE"
