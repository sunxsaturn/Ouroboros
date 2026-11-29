#!/usr/bin/env bash
# Read-only workstation inventory. No sudo, writes, mounts, or service changes.
set -euo pipefail

section() { printf '\n===== %s =====\n' "$1"; }
show() {
    local title="$1"; shift
    section "$title"
    if command -v "$1" >/dev/null 2>&1; then
        "$@" 2>&1 || printf '[command returned non-zero; see output above]\n'
    else
        printf '[not installed: %s]\n' "$1"
    fi
}

section 'OS release'
if [[ -r /etc/os-release ]]; then sed -n -E '/^(NAME|VERSION|ID|ID_LIKE)=/p' /etc/os-release; else echo '[unavailable]'; fi
show 'Kernel' uname -srmo
show 'CPU and virtualization flags' lscpu
show 'Memory' free -h
show 'PCI devices (GPU/network/controller)' lspci -nnk
show 'Block devices (no serial numbers)' lsblk -o NAME,PATH,SIZE,TYPE,FSTYPE,UUID,MOUNTPOINTS,MODEL
show 'Mounted filesystems' findmnt -r -o TARGET,SOURCE,FSTYPE,OPTIONS
section 'Protected path status (metadata only)'
if command -v findmnt >/dev/null 2>&1 && findmnt --mountpoint /mnt/storage >/dev/null 2>&1; then
    findmnt --mountpoint /mnt/storage -o TARGET,SOURCE,FSTYPE,OPTIONS
else
    printf '/mnt/storage is not a distinct mountpoint. No action taken.\n'
fi
section 'Display connectors'
if [[ -d /sys/class/drm ]]; then
    for connector in /sys/class/drm/card*-*; do
        [[ -r "$connector/status" ]] || continue
        printf '%s: %s\n' "$(basename "$connector")" "$(cat "$connector/status")"
        if [[ -r "$connector/modes" ]]; then sed -n '1,12p' "$connector/modes" | sed 's/^/  mode: /'; fi
    done
else echo '[DRM sysfs unavailable]'; fi
show 'Hyprland monitor report' hyprctl monitors all
show 'KScreen output report' kscreen-doctor -o
show 'Network device state' nmcli -t -f DEVICE,TYPE,STATE device status
section 'KVM availability'
if [[ -c /dev/kvm ]]; then ls -l /dev/kvm; else echo '/dev/kvm is not available to this user/session.'; fi
section 'Runner service units (names only)'
if command -v systemctl >/dev/null 2>&1; then systemctl list-units --all --no-legend 'actions.runner*' 2>&1 || true; else echo '[systemctl unavailable]'; fi
section 'Container and VM tools'
for tool in qemu-system-x86_64 virt-install podman docker gh git python; do
    if command -v "$tool" >/dev/null 2>&1; then printf '%s: %s\n' "$tool" "$(command -v "$tool")"; else printf '%s: not installed\n' "$tool"; fi
done
printf '\nInventory complete. This script made no system changes. Review output before sharing.\n'
