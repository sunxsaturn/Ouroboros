#!/usr/bin/env bash
# Persistently mount only explicitly allowlisted data filesystems.
# Never discovers, formats, repairs, or guesses mounts for unknown disks.
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
MANIFEST="${OUROBOROS_STORAGE_MANIFEST:-$ROOT/manifests/storage-mounts.local.tsv}"
MODE="${1:---dry-run}"

# Keep fstab fields to a conservative token grammar. Whitespace, separators,
# comments and shell metacharacters must never become extra fstab columns.
FSTYPE_PATTERN='^(ext2|ext3|ext4|btrfs|xfs|vfat|exfat|ntfs3|f2fs|jfs)$'
OPTIONS_PATTERN='^[A-Za-z0-9][A-Za-z0-9@._=:+-]*(,[A-Za-z0-9][A-Za-z0-9@._=:+-]*){0,31}$'
MAX_OPTIONS_LENGTH=256

# Validate the manifest path lexically before any filesystem operation.
# This rejects the protected path before -f, read, or any path resolution can
# inspect it. Symlink components are refused to prevent indirect traversal.
validate_manifest_path() {
    local candidate="$1" current="/" component
    local -a components=()

    if [[ "$candidate" != /* ]]; then
        echo "Refusing: storage manifest path must be absolute." >&2
        exit 4
    fi

    IFS='/' read -r -a components <<< "$candidate"
    for component in "${components[@]}"; do
        case "$component" in
            "") continue ;;
            "."|"..")
                echo "Refusing: storage manifest path contains a dot component." >&2
                exit 4
                ;;
        esac
        current="${current%/}/$component"
        if [[ "$current" == "/mnt/storage" ]]; then
            echo "Refusing: the protected /mnt/storage path must never be accessed." >&2
            exit 4
        fi
        if [[ -L "$current" ]]; then
            echo "Refusing: symlink components in the storage manifest path are not allowed." >&2
            exit 4
        fi
    done
}

validate_manifest_path "$MANIFEST"

if [[ "$MODE" != "--dry-run" && "$MODE" != "--apply" ]] || (( $# > 1 )); then
    echo "Usage: $0 [--dry-run|--apply]" >&2
    exit 2
fi
if [[ ! -f "$MANIFEST" ]]; then
    echo "No machine-local storage allowlist is configured; no disks will be inspected or changed."
    exit 0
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
    [[ -z "${uuid:-}" || "$uuid" == \#* ]] && continue
    if [[ -z "${target:-}" || -z "${fstype:-}" || -z "${options:-}" ||
          ! "$uuid" =~ ^[[:xdigit:]]{8}-[[:xdigit:]]{4}-[[:xdigit:]]{4}-[[:xdigit:]]{4}-[[:xdigit:]]{12}$ ]]; then
        echo "Invalid storage allowlist row; expected a UUID, direct /mnt target, filesystem type and options." >&2
        exit 4
    fi
    if [[ ! "$fstype" =~ $FSTYPE_PATTERN ]]; then
        echo "Refusing unsafe filesystem type syntax in the storage allowlist." >&2
        exit 4
    fi
    if (( ${#options} > MAX_OPTIONS_LENGTH )) || [[ ! "$options" =~ $OPTIONS_PATTERN ]]; then
        echo "Refusing unsafe mount-option syntax; use up to 32 comma-separated fstab option tokens." >&2
        exit 4
    fi
    IFS=',' read -r -a option_tokens <<< "$options"
    declare -A SEEN_OPTION=()
    for option in "${option_tokens[@]}"; do
        if [[ -n "${SEEN_OPTION[$option]:-}" ]]; then
            echo "Refusing duplicate mount option: $option" >&2
            exit 4
        fi
        SEEN_OPTION[$option]=1
        case "$option" in
            defaults|noatime|relatime|strictatime|nodiratime|lazytime|sync|async|ro|rw|nofail|noauto|discard|nodiscard|flush|nodev|nosuid|noexec|utf8|windows_names|x-systemd.automount)
                ;;
            *)
                if [[ "$option" =~ ^(uid|gid)=[0-9]{1,10}$ ||
                      "$option" =~ ^(umask|fmask|dmask)=[0-7]{3,4}$ ||
                      "$option" =~ ^shortname=(lower|winnt|mixed)$ ||
                      "$option" =~ ^x-systemd.(device|mount)-timeout=[0-9]+(ms|s|min)$ ||
                      "$option" =~ ^(subvol)=[A-Za-z0-9@._+-]{1,128}$ ||
                      "$option" =~ ^subvolid=[0-9]{1,12}$ ||
                      "$option" =~ ^(compress|compress-force)=(zlib|lzo|zstd(:[0-9]{1,2})?)$ ]]; then
                    ;;
                else
                    echo "Refusing unsupported or privileged mount option: $option" >&2
                    exit 4
                fi
                ;;
        esac
    done
    target_name="${target#/mnt/}"
    if [[ ! "$target" =~ ^/mnt/[^/]+$ || "$target" == /mnt/storage || "$target_name" == "." || "$target_name" == ".." ]]; then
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
    echo "A machine-local storage allowlist is present; device identifiers and mount paths are withheld from output."
fi

for i in "${!UUIDS[@]}"; do
    uuid="${UUIDS[$i]}"; target="${TARGETS[$i]}"; fstype="${FSTYPES[$i]}"; options="${OPTIONS[$i]}"
    escaped_target="${target// /\\040}"

    if [[ "$MODE" == "--dry-run" ]]; then
        printf 'Would configure one explicitly allowlisted data mount (filesystem type: %s); private identifiers and mount paths withheld.\n' "$fstype"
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

    mounted_source="$(findmnt --noheadings --raw --mountpoint "$target" --output SOURCE 2>/dev/null || true)"
    if [[ -n "$mounted_source" ]]; then
        if [[ "$(readlink -f -- "$mounted_source")" != "$(readlink -f -- "$device")" ]]; then
            echo "Refusing: $target is already mounted from a different device." >&2
            exit 5
        fi
    else
        if [[ -e "$target" && ! -d "$target" ]]; then
            echo "Refusing: mount target exists but is not a directory: $target" >&2
            exit 5
        fi
        if [[ -d "$target" ]] && [[ -n "$(find "$target" -mindepth 1 -maxdepth 1 -print -quit)" ]]; then
            echo "Refusing: mount target is not empty: $target" >&2
            exit 5
        fi
        install -d -m 0755 -- "$target"
    fi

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
        stamp="$(date +%Y%m%d-%H%M%S)"
        backup="/etc/fstab.backup.$stamp"
        suffix=0
        while [[ -e "$backup" ]]; do
            ((suffix += 1))
            backup="/etc/fstab.backup.$stamp.$suffix"
        done
        temp_fstab="$(mktemp /etc/.fstab.arch-hyprland-desktop.XXXXXX)"
        trap 'rm -f -- "${temp_fstab:-}"' EXIT
        cp -a /etc/fstab "$backup"
        cat /etc/fstab > "$temp_fstab"
        printf 'UUID=%s %s %s %s 0 2\n' "$uuid" "$escaped_target" "$fstype" "$options" >> "$temp_fstab"
        findmnt --verify --verbose --tab-file "$temp_fstab"
        install -m 0644 "$temp_fstab" /etc/fstab
        rm -f -- "$temp_fstab"
        trap - EXIT
    fi

    findmnt --verify --verbose --tab-file /etc/fstab
    if [[ -z "$mounted_source" ]]; then
        systemctl daemon-reload
        mount -- "$target"
    fi
    printf 'Mounted and persisted: %s at %s\n' "$uuid" "$target"
done

OPTIONS_PATTERN='^[A-Za-z0-9][A-Za-z0-9._=:+-]*(,[A-Za-z0-9][A-Za-z0-9._=:+-]*){0,31}$'
MAX_OPTIONS_LENGTH=256

# Validate the manifest path lexically before any filesystem operation.
# This rejects the protected path before -f, read, or any path resolution can
# inspect it. Symlink components are refused to prevent indirect traversal.
validate_manifest_path() {
    local candidate="$1" current="/" component
    local -a components=()

    if [[ "$candidate" != /* ]]; then
        echo "Refusing: storage manifest path must be absolute." >&2
        exit 4
    fi

    IFS='/' read -r -a components <<< "$candidate"
    for component in "${components[@]}"; do
        case "$component" in
            "") continue ;;
            "."|"..")
                echo "Refusing: storage manifest path contains a dot component." >&2
                exit 4
                ;;
        esac
        current="${current%/}/$component"
        if [[ "$current" == "/mnt/storage" ]]; then
            echo "Refusing: the protected /mnt/storage path must never be accessed." >&2
            exit 4
        fi
        if [[ -L "$current" ]]; then
            echo "Refusing: symlink components in the storage manifest path are not allowed." >&2
            exit 4
        fi
    done
}

validate_manifest_path "$MANIFEST"

if [[ "$MODE" != "--dry-run" && "$MODE" != "--apply" ]] || (( $# > 1 )); then
    echo "Usage: $0 [--dry-run|--apply]" >&2
    exit 2
fi
if [[ ! -f "$MANIFEST" ]]; then
    echo "No machine-local storage allowlist is configured; no disks will be inspected or changed."
    exit 0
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
    [[ -z "${uuid:-}" || "$uuid" == \#* ]] && continue
    if [[ -z "${target:-}" || -z "${fstype:-}" || -z "${options:-}" ||
          ! "$uuid" =~ ^[[:xdigit:]]{8}-[[:xdigit:]]{4}-[[:xdigit:]]{4}-[[:xdigit:]]{4}-[[:xdigit:]]{12}$ ]]; then
        echo "Invalid storage allowlist row; expected a UUID, direct /mnt target, filesystem type and options." >&2
        exit 4
    fi
    if [[ ! "$fstype" =~ $FSTYPE_PATTERN ]]; then
        echo "Refusing unsafe filesystem type syntax in the storage allowlist." >&2
        exit 4
    fi
    if (( ${#options} > MAX_OPTIONS_LENGTH )) || [[ ! "$options" =~ $OPTIONS_PATTERN ]]; then
        echo "Refusing unsafe mount-option syntax; use up to 32 comma-separated fstab option tokens." >&2
        exit 4
    fi
    target_name="${target#/mnt/}"
    if [[ ! "$target" =~ ^/mnt/[^/]+$ || "$target" == /mnt/storage || "$target_name" == "." || "$target_name" == ".." ]]; then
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
    echo "A machine-local storage allowlist is present; device identifiers and mount paths are withheld from output."
fi

for i in "${!UUIDS[@]}"; do
    uuid="${UUIDS[$i]}"; target="${TARGETS[$i]}"; fstype="${FSTYPES[$i]}"; options="${OPTIONS[$i]}"
    escaped_target="${target// /\\040}"

    if [[ "$MODE" == "--dry-run" ]]; then
        printf 'Would configure one explicitly allowlisted data mount (filesystem type: %s); private identifiers and mount paths withheld.\n' "$fstype"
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

    mounted_source="$(findmnt --noheadings --raw --mountpoint "$target" --output SOURCE 2>/dev/null || true)"
    if [[ -n "$mounted_source" ]]; then
        if [[ "$(readlink -f -- "$mounted_source")" != "$(readlink -f -- "$device")" ]]; then
            echo "Refusing: $target is already mounted from a different device." >&2
            exit 5
        fi
    else
        if [[ -e "$target" && ! -d "$target" ]]; then
            echo "Refusing: mount target exists but is not a directory: $target" >&2
            exit 5
        fi
        if [[ -d "$target" ]] && [[ -n "$(find "$target" -mindepth 1 -maxdepth 1 -print -quit)" ]]; then
            echo "Refusing: mount target is not empty: $target" >&2
            exit 5
        fi
        install -d -m 0755 -- "$target"
    fi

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
        stamp="$(date +%Y%m%d-%H%M%S)"
        backup="/etc/fstab.backup.$stamp"
        suffix=0
        while [[ -e "$backup" ]]; do
            ((suffix += 1))
            backup="/etc/fstab.backup.$stamp.$suffix"
        done
        temp_fstab="$(mktemp /etc/.fstab.arch-hyprland-desktop.XXXXXX)"
        trap 'rm -f -- "${temp_fstab:-}"' EXIT
        cp -a /etc/fstab "$backup"
        cat /etc/fstab > "$temp_fstab"
        printf 'UUID=%s %s %s %s 0 2\n' "$uuid" "$escaped_target" "$fstype" "$options" >> "$temp_fstab"
        findmnt --verify --verbose --tab-file "$temp_fstab"
        install -m 0644 "$temp_fstab" /etc/fstab
        rm -f -- "$temp_fstab"
        trap - EXIT
    fi

    findmnt --verify --verbose --tab-file /etc/fstab
    if [[ -z "$mounted_source" ]]; then
        systemctl daemon-reload
        mount -- "$target"
    fi
    printf 'Mounted and persisted: %s at %s\n' "$uuid" "$target"
done

MAX_OPTIONS_LENGTH=256

# Validate the manifest path lexically before any filesystem operation.
# This rejects the protected path before -f, read, or any path resolution can
# inspect it. Symlink components are refused to prevent indirect traversal.
validate_manifest_path() {
    local candidate="$1" current="/" component
    local -a components=()

    if [[ "$candidate" != /* ]]; then
        echo "Refusing: storage manifest path must be absolute." >&2
        exit 4
    fi

    IFS='/' read -r -a components <<< "$candidate"
    for component in "${components[@]}"; do
        case "$component" in
            "") continue ;;
            "."|"..")
                echo "Refusing: storage manifest path contains a dot component." >&2
                exit 4
                ;;
        esac
        current="${current%/}/$component"
        if [[ "$current" == "/mnt/storage" ]]; then
            echo "Refusing: the protected /mnt/storage path must never be accessed." >&2
            exit 4
        fi
        if [[ -L "$current" ]]; then
            echo "Refusing: symlink components in the storage manifest path are not allowed." >&2
            exit 4
        fi
    done
}

validate_manifest_path "$MANIFEST"

if [[ "$MODE" != "--dry-run" && "$MODE" != "--apply" ]] || (( $# > 1 )); then
    echo "Usage: $0 [--dry-run|--apply]" >&2
    exit 2
fi
if [[ ! -f "$MANIFEST" ]]; then
    echo "No machine-local storage allowlist is configured; no disks will be inspected or changed."
    exit 0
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
    [[ -z "${uuid:-}" || "$uuid" == \#* ]] && continue
    if [[ -z "${target:-}" || -z "${fstype:-}" || -z "${options:-}" ||
          ! "$uuid" =~ ^[[:xdigit:]]{8}-[[:xdigit:]]{4}-[[:xdigit:]]{4}-[[:xdigit:]]{4}-[[:xdigit:]]{12}$ ]]; then
        echo "Invalid storage allowlist row; expected a UUID, direct /mnt target, filesystem type and options." >&2
        exit 4
    fi
    if [[ ! "$fstype" =~ $FSTYPE_PATTERN ]]; then
        echo "Refusing unsafe filesystem type syntax in the storage allowlist." >&2
        exit 4
    fi
    if (( ${#options} > MAX_OPTIONS_LENGTH )) || [[ ! "$options" =~ $OPTIONS_PATTERN ]]; then
        echo "Refusing unsafe mount-option syntax; use up to 32 comma-separated fstab option tokens." >&2
        exit 4
    fi
    IFS=',' read -r -a option_tokens <<< "$options"
    declare -A SEEN_OPTION=()
    for option in "${option_tokens[@]}"; do
        if [[ -n "${SEEN_OPTION[$option]:-}" ]]; then
            echo "Refusing duplicate mount option: $option" >&2
            exit 4
        fi
        SEEN_OPTION[$option]=1
        case "$option" in
            defaults|noatime|relatime|strictatime|nodiratime|lazytime|sync|async|ro|rw|nofail|noauto|discard|nodiscard|flush|nodev|nosuid|noexec|utf8|windows_names|x-systemd.automount)
                ;;
            *)
                if [[ "$option" =~ ^(uid|gid)=[0-9]{1,10}$ ||
                      "$option" =~ ^(umask|fmask|dmask)=[0-7]{3,4}$ ||
                      "$option" =~ ^shortname=(lower|winnt|mixed)$ ||
                      "$option" =~ ^x-systemd.(device|mount)-timeout=[0-9]+(ms|s|min)$ ||
                      "$option" =~ ^(subvol)=[A-Za-z0-9@._+-]{1,128}$ ||
                      "$option" =~ ^subvolid=[0-9]{1,12}$ ||
                      "$option" =~ ^(compress|compress-force)=(zlib|lzo|zstd(:[0-9]{1,2})?)$ ]]; then
                    ;;
                else
                    echo "Refusing unsupported or privileged mount option: $option" >&2
                    exit 4
                fi
                ;;
        esac
    done
    target_name="${target#/mnt/}"
    if [[ ! "$target" =~ ^/mnt/[^/]+$ || "$target" == /mnt/storage || "$target_name" == "." || "$target_name" == ".." ]]; then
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
    echo "A machine-local storage allowlist is present; device identifiers and mount paths are withheld from output."
fi

for i in "${!UUIDS[@]}"; do
    uuid="${UUIDS[$i]}"; target="${TARGETS[$i]}"; fstype="${FSTYPES[$i]}"; options="${OPTIONS[$i]}"
    escaped_target="${target// /\\040}"

    if [[ "$MODE" == "--dry-run" ]]; then
        printf 'Would configure one explicitly allowlisted data mount (filesystem type: %s); private identifiers and mount paths withheld.\n' "$fstype"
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

    mounted_source="$(findmnt --noheadings --raw --mountpoint "$target" --output SOURCE 2>/dev/null || true)"
    if [[ -n "$mounted_source" ]]; then
        if [[ "$(readlink -f -- "$mounted_source")" != "$(readlink -f -- "$device")" ]]; then
            echo "Refusing: $target is already mounted from a different device." >&2
            exit 5
        fi
    else
        if [[ -e "$target" && ! -d "$target" ]]; then
            echo "Refusing: mount target exists but is not a directory: $target" >&2
            exit 5
        fi
        if [[ -d "$target" ]] && [[ -n "$(find "$target" -mindepth 1 -maxdepth 1 -print -quit)" ]]; then
            echo "Refusing: mount target is not empty: $target" >&2
            exit 5
        fi
        install -d -m 0755 -- "$target"
    fi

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
        stamp="$(date +%Y%m%d-%H%M%S)"
        backup="/etc/fstab.backup.$stamp"
        suffix=0
        while [[ -e "$backup" ]]; do
            ((suffix += 1))
            backup="/etc/fstab.backup.$stamp.$suffix"
        done
        temp_fstab="$(mktemp /etc/.fstab.arch-hyprland-desktop.XXXXXX)"
        trap 'rm -f -- "${temp_fstab:-}"' EXIT
        cp -a /etc/fstab "$backup"
        cat /etc/fstab > "$temp_fstab"
        printf 'UUID=%s %s %s %s 0 2\n' "$uuid" "$escaped_target" "$fstype" "$options" >> "$temp_fstab"
        findmnt --verify --verbose --tab-file "$temp_fstab"
        install -m 0644 "$temp_fstab" /etc/fstab
        rm -f -- "$temp_fstab"
        trap - EXIT
    fi

    findmnt --verify --verbose --tab-file /etc/fstab
    if [[ -z "$mounted_source" ]]; then
        systemctl daemon-reload
        mount -- "$target"
    fi
    printf 'Mounted and persisted: %s at %s\n' "$uuid" "$target"
done

OPTIONS_PATTERN='^[A-Za-z0-9][A-Za-z0-9._=:+-]*(,[A-Za-z0-9][A-Za-z0-9._=:+-]*){0,31}$'
MAX_OPTIONS_LENGTH=256

# Validate the manifest path lexically before any filesystem operation.
# This rejects the protected path before -f, read, or any path resolution can
# inspect it. Symlink components are refused to prevent indirect traversal.
validate_manifest_path() {
    local candidate="$1" current="/" component
    local -a components=()

    if [[ "$candidate" != /* ]]; then
        echo "Refusing: storage manifest path must be absolute." >&2
        exit 4
    fi

    IFS='/' read -r -a components <<< "$candidate"
    for component in "${components[@]}"; do
        case "$component" in
            "") continue ;;
            "."|"..")
                echo "Refusing: storage manifest path contains a dot component." >&2
                exit 4
                ;;
        esac
        current="${current%/}/$component"
        if [[ "$current" == "/mnt/storage" ]]; then
            echo "Refusing: the protected /mnt/storage path must never be accessed." >&2
            exit 4
        fi
        if [[ -L "$current" ]]; then
            echo "Refusing: symlink components in the storage manifest path are not allowed." >&2
            exit 4
        fi
    done
}

validate_manifest_path "$MANIFEST"

if [[ "$MODE" != "--dry-run" && "$MODE" != "--apply" ]] || (( $# > 1 )); then
    echo "Usage: $0 [--dry-run|--apply]" >&2
    exit 2
fi
if [[ ! -f "$MANIFEST" ]]; then
    echo "No machine-local storage allowlist is configured; no disks will be inspected or changed."
    exit 0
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
    [[ -z "${uuid:-}" || "$uuid" == \#* ]] && continue
    if [[ -z "${target:-}" || -z "${fstype:-}" || -z "${options:-}" ||
          ! "$uuid" =~ ^[[:xdigit:]]{8}-[[:xdigit:]]{4}-[[:xdigit:]]{4}-[[:xdigit:]]{4}-[[:xdigit:]]{12}$ ]]; then
        echo "Invalid storage allowlist row; expected a UUID, direct /mnt target, filesystem type and options." >&2
        exit 4
    fi
    if [[ ! "$fstype" =~ $FSTYPE_PATTERN ]]; then
        echo "Refusing unsafe filesystem type syntax in the storage allowlist." >&2
        exit 4
    fi
    if (( ${#options} > MAX_OPTIONS_LENGTH )) || [[ ! "$options" =~ $OPTIONS_PATTERN ]]; then
        echo "Refusing unsafe mount-option syntax; use up to 32 comma-separated fstab option tokens." >&2
        exit 4
    fi
    target_name="${target#/mnt/}"
    if [[ ! "$target" =~ ^/mnt/[^/]+$ || "$target" == /mnt/storage || "$target_name" == "." || "$target_name" == ".." ]]; then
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
    echo "A machine-local storage allowlist is present; device identifiers and mount paths are withheld from output."
fi

for i in "${!UUIDS[@]}"; do
    uuid="${UUIDS[$i]}"; target="${TARGETS[$i]}"; fstype="${FSTYPES[$i]}"; options="${OPTIONS[$i]}"
    escaped_target="${target// /\\040}"

    if [[ "$MODE" == "--dry-run" ]]; then
        printf 'Would configure one explicitly allowlisted data mount (filesystem type: %s); private identifiers and mount paths withheld.\n' "$fstype"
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

    mounted_source="$(findmnt --noheadings --raw --mountpoint "$target" --output SOURCE 2>/dev/null || true)"
    if [[ -n "$mounted_source" ]]; then
        if [[ "$(readlink -f -- "$mounted_source")" != "$(readlink -f -- "$device")" ]]; then
            echo "Refusing: $target is already mounted from a different device." >&2
            exit 5
        fi
    else
        if [[ -e "$target" && ! -d "$target" ]]; then
            echo "Refusing: mount target exists but is not a directory: $target" >&2
            exit 5
        fi
        if [[ -d "$target" ]] && [[ -n "$(find "$target" -mindepth 1 -maxdepth 1 -print -quit)" ]]; then
            echo "Refusing: mount target is not empty: $target" >&2
            exit 5
        fi
        install -d -m 0755 -- "$target"
    fi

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
        stamp="$(date +%Y%m%d-%H%M%S)"
        backup="/etc/fstab.backup.$stamp"
        suffix=0
        while [[ -e "$backup" ]]; do
            ((suffix += 1))
            backup="/etc/fstab.backup.$stamp.$suffix"
        done
        temp_fstab="$(mktemp /etc/.fstab.arch-hyprland-desktop.XXXXXX)"
        trap 'rm -f -- "${temp_fstab:-}"' EXIT
        cp -a /etc/fstab "$backup"
        cat /etc/fstab > "$temp_fstab"
        printf 'UUID=%s %s %s %s 0 2\n' "$uuid" "$escaped_target" "$fstype" "$options" >> "$temp_fstab"
        findmnt --verify --verbose --tab-file "$temp_fstab"
        install -m 0644 "$temp_fstab" /etc/fstab
        rm -f -- "$temp_fstab"
        trap - EXIT
    fi

    findmnt --verify --verbose --tab-file /etc/fstab
    if [[ -z "$mounted_source" ]]; then
        systemctl daemon-reload
        mount -- "$target"
    fi
    printf 'Mounted and persisted: %s at %s\n' "$uuid" "$target"
done
