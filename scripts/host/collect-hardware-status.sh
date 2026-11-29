#!/usr/bin/env bash
# Read-only M2 hardware status collector. Never changes device, service, or disk state.
set -u

section() { printf '\n===== %s =====\n' "$1"; }
run_optional() {
    local title="$1"; shift
    section "$title"
    if command -v "$1" >/dev/null 2>&1; then
        "$@" 2>&1 || printf '[check unavailable or returned non-zero; no changes made]\n'
    else
        printf '[not installed: %s]\n' "$1"
    fi
}

section 'Host'
if [[ -r /etc/os-release ]]; then
    sed -n -E '/^(NAME|VERSION|ID)=/p' /etc/os-release
fi
run_optional 'Kernel' uname -sr
run_optional 'CPU model' lscpu
run_optional 'PCI graphics and network devices' lspci -nnk

run_optional 'OpenGL renderer' glxinfo -B
run_optional 'Vulkan summary' vulkaninfo --summary
run_optional 'Video acceleration capabilities' vainfo

section 'Display connectors and advertised modes'
if [[ -d /sys/class/drm ]]; then
    for connector in /sys/class/drm/card*-*; do
        [[ -r "$connector/status" ]] || continue
        printf '%s: %s\n' "$(basename "$connector")" "$(cat "$connector/status")"
        if [[ -r "$connector/modes" ]]; then
            sed -n '1,20p' "$connector/modes" | sed 's/^/  mode: /'
        fi
    done
else
    printf '[DRM connector information unavailable]\n'
fi
run_optional 'Hyprland active monitor modes' hyprctl monitors all

section 'Audio'
run_optional 'PipeWire and WirePlumber service state' systemctl --user is-active pipewire.service wireplumber.service
run_optional 'PipeWire graph and default devices' wpctl status
run_optional 'PulseAudio compatibility server' pactl info

section 'Network and Wake-on-LAN capability (read-only)'
if [[ -d /sys/class/net/enp8s0 ]]; then
    run_optional 'Wired NIC driver and firmware' ethtool -i enp8s0
    run_optional 'Wired NIC Wake-on-LAN capabilities and current state' ethtool enp8s0
else
    printf '[reference interface enp8s0 not present; no interface changes made]\n'
fi

section 'Keyboard configuration'
run_optional 'System keyboard configuration' localectl status

section 'Relevant service state'
run_optional 'NetworkManager and display manager' systemctl is-active NetworkManager.service sddm.service

printf '\nHardware status collection complete. This script is read-only: it does not install packages, send network packets, change Wake-on-LAN, restart services, alter display/audio settings, or inspect storage.\n'
