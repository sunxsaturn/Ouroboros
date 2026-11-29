#!/usr/bin/env bash
# Persistently mount only explicitly allowlisted data filesystems.
# Never discovers, formats, repairs, or guesses mounts for unknown disks.
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
MANIFEST="$ROOT/manifests/storage-mounts.tsv"
MODE="${1:---dry-run}"

if [[ "$MODE" != "--dry-run" && "$MODE" != "--apply" ]] || (( $# > 1 )); then
    echo "Usage: $0 [--dry-run|--apply]" >&2
    exit 2
fi
if [[ ! -f "$MANIFEST" ]]; then
    echo "Missing storage allowlist: $MANIFEST" >&2
    exit 2
fi
if [[ "$MODE" == "--apply" ]]; then
    if [[ ! -r /etc/os-release ]] || ! grep -qE '^ID=arch$' /etc/os-release; then
        echo "Refusing: storage setup is supported only on Arch Linux." >&2
        exit 3
    fi
    if (( EUID != 0 )); then
        echo "Refusing: --apply must run through sudo on the intended Arch host." >&2
        exit 3
    fi
fi

declare -A SEEN_UUID=()
declare -A SEEN_TARGET=()
declare -a UUIDS=() TARGETS=() FSTYPES=() OPTIONS=()
while IFS=$'\t' read -r uuid target fstype options || [[ -n "${uuid:-}" ]]; do
    [[ -z "${uuid:-}" || "$uuid" == \\#* ]] && continue
    if [[ -z "${target:-}" || -z "${fstype:-}" || -z "${options:-}" ]]; then
        echo "Invalid storage manifest row for UUID: $uuid" >&2
        exit 4
    fi
    if [[ "$target" != /mnt/* || "$target" == /mnt/storage || "$target" == /mnt/storage/* ]]; then
        echo "Refusing protected or unsupported mount target: $target" >&2
        exit 4
    fi
    if [[ "$target" == *$'\n'* || "$target" == *$'\t'* || "$target" == *\\* ]]; then
        echo "Refusing unsafe mount target syntax: $target" >&2
        exit 4
    fi
    if [[ -n "${SEEN_UUID[$uuid]:-}" || -n "${SEEN_TARGET[$target]:-}" ]]; then
        echo "Duplicate UUID or mount target in storage manifest." >&2
        exit 4
    fi
    SEEN_UUID[$uuid]=1
    SEEN_TARGET[$target]=1
    UUIDS+=("$uuid"); TARGETS+=("$target"); FSTYPES+=("$fstype"); OPTIONS+=("$options")
done < "$MANIFEST"

if (( ${#UUIDS[@]} == 0 )); then
    echo "Storage allowlist is empty; nothing to do."
    exit 0
fi

if [[ "$MODE" == "--dry-run" ]]; then
    echo "PLAN ONLY — no directories, filesystems, or mount configuration will be changed."
fi

for i in "${!UUIDS[@]}"; do
    uuid="${UUIDS[$i]}"; target="${TARGETS[$i]}"; fstype="${FSTYPES[$i]}"; options="${OPTIONS[$i]}"
    escaped_target="${target// /\\040}"

    if [[ "$MODE" == "--dry-run" ]]; then
        printf 'Would mount UUID=%s (%s) at %s with options %s\n' "$uuid" "$fstype" "$target" "$options"
        continue
    fi

    device="$(blkid -U "$uuid" 2>/dev/null || true)"
    if [[ -z "$device" || ! -b "$device" ]]; then
        echo "Refusing: allowlisted UUID $uuid is not present as a block device." >&2
        exit 5
    fi
    actual_type="$(blkid -s TYPE -o value "$device")"
    if [[ "$actual_type" != "$fstype" ]]; then
        echo "Refusing: UUID $uuid has filesystem $actual_type, expected $fstype." >&2
        exit 5
    fi
    if [[ -L "$target" ]]; then
        echo "Refusing symlink mount target: $target" >&2
        exit 5
    fi
    install -d -m 0755 -- "$target"

    mapfile -t by_uuid < <(awk -v src="UUID=$uuid" '$1 == src {print $2 " " $3}' /etc/fstab)
    if (( ${#by_uuid[@]} > 1 )); then
        echo "Refusing duplicate fstab entries for UUID $uuid." >&2
        exit 5
    elif (( ${#by_uuid[@]} == 1 )); then
        if [[ "${by_uuid[0]}" != "$escaped_target $fstype" ]]; then
            echo "Refusing: existing fstab entry for UUID $uuid has a different target or filesystem." >&2
            exit 5
        fi
    else
        if awk -v tgt="$escaped_target" '$2 == tgt {found=1} END {exit !found}' /etc/fstab; then
            echo "Refusing: target $target is already assigned to another fstab source." >&2
            exit 5
        fi
        cp -a /etc/fstab "/etc/fstab.backup.$(date +%Y%m%d-%H%M%S)"
        printf 'UUID=%s %s %s %s 0 2\n' "$uuid" "$escaped_target" "$fstype" "$options" >> /etc/fstab
    fi

    findmnt --verify --verbose --tab-file /etc/fstab
    mounted_source="$(findmnt --noheadings --raw --mountpoint "$target" --output SOURCE 2>/dev/null || true)"
    if [[ -n "$mounted_source" ]]; then
        if [[ "$(readlink -f -- "$mounted_source")" != "$(readlink -f -- "$device")" ]]; then
            echo "Refusing: $target is already mounted from a different device." >&2
            exit 5
        fi
    else
        systemctl daemon-reload
        mount -- "$target"
    fi
    printf 'Mounted and persisted: %s at %s\n' "$uuid" "$target"
done
