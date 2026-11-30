# M2 Physical Hardware Integration

> **Historical status snapshot (2026-11-29).** This report records the diagnostics tooling and planned M2 procedure at that date. It is not the current hardware acceptance state. See the [current M2 physical acceptance record](m2-hardware-acceptance.md) for the remaining external Wake-on-LAN gate and the verified workstation results.


**Project version:** `0.1.0-alpha.14`  
**Status:** Diagnostic tooling and acceptance procedure added; physical acceptance remains pending.

## Safety boundary

M2 separates read-only evidence collection from tests requiring user action or a physical power-state transition.

- The hardware collector is read-only and does not require root.
- It does not install packages, send packets, alter NIC settings, restart services, change audio/display configuration, or inspect storage.
- No suspend, shutdown, reboot, or remote power-on test is initiated automatically.
- CI does not modify the working desktop. A successful physical-runner CI job validates the test suite and non-destructive preflight; it is not, by itself, proof of every hardware capability.
- A Wake-on-LAN packet test requires a second device and a deliberate powered-off/sleep state; it is not simulated or claimed from `ethtool` output.
- End-to-end audio playback requires an actual output device and human confirmation that sound was heard. Device enumeration alone is not playback evidence.

## Read-only collection

Run from the repository root on the physical Arch workstation:

```bash
bash scripts/host/collect-hardware-status.sh
```

The collector reports OS/kernel, PCI driver bindings, OpenGL/Vulkan/video acceleration availability, connected display modes, Hyprland monitor state, PipeWire/WirePlumber state, audio endpoints, wired NIC capabilities, keyboard configuration and relevant service state. It intentionally excludes all storage inventory.

Review output for private information before sharing it. Never include storage inventory or data from the protected `/mnt/storage` path.

## Acceptance checklist

| Area | Evidence required | Current status |
|---|---|---|
| AMD GPU | RX 6750 XT bound to `amdgpu`; OpenGL renderer identifies Mesa; RADV Vulkan summary succeeds | Pending recorded current-host evidence |
| Display | Actual connected output and EDID-advertised 2560×1440 at 155 Hz mode; Hyprland uses intended mode | Pending recorded current-host evidence |
| Audio | PipeWire/WirePlumber active; intended sink/source visible; successful audible playback and microphone capture | Enumeration and end-to-end confirmation pending |
| Network | NetworkManager active; expected wired NIC and driver visible | Pending recorded current-host evidence |
| Keyboard | `us(intl)` active and dead-key behavior confirmed | Pending recorded current-host evidence |
| Wake-on-LAN | NIC supports magic packet; persistent service enabled; a second device successfully wakes the workstation | Capability/configuration and external wake test pending |
| Storage | Existing mount policy remains unchanged; protected data boundary is excluded from M2 diagnostics | No storage operations performed |

## Acceptance rules

1. Record the collector output after reviewing it for private information.
2. Do not change the monitor mode merely because a mode is advertised; confirm the connected display and current session first.
3. Do not enable or alter Wake-on-LAN as part of diagnostics. The separate installer has an explicit apply path and is not run by CI.
4. Do not claim audio playback based only on a visible sink or successful PipeWire connection.
5. A physical Wake-on-LAN test is a separately scheduled, user-approved test; no power transition is initiated by this milestone tooling.

M2 remains open until the required physical evidence is recorded. Green CI and a working Hyprland session do not substitute for the outstanding hardware acceptance evidence.
