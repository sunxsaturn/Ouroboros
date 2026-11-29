# M2 — Physical Hardware Acceptance Record

**Project version at record:** 0.1.0-alpha.15  
**Acceptance state:** In progress; configuration and functional checks are recorded, external wake validation remains open.

## Verified on the physical workstation

| Area | Evidence | Result |
|---|---|---|
| Desktop session | User confirmed successful boot into the Hyprland desktop with SDDM, Waybar and Kitty available | PASS |
| GPU and Vulkan | AMD discrete GPU and integrated GPU enumerated by RADV; Vulkan summary returned successfully | PASS |
| Display | Active Hyprland output at 2560×1440, 155 Hz, scale 1 | PASS |
| Keyboard | System and attached keyboards report US International with dead keys | PASS |
| Audio playback | User confirmed audible H510-PRO headset playback | PASS |
| Audio capture | PipeWire exposed the H510-PRO mono capture node; default source was switched from PCM2902 to headset; user confirmed live microphone recording | PASS |
| Audio services | PipeWire and WirePlumber user services active | PASS |
| Wired network | Ethernet link detected; 1 Gb/s full duplex reported | PASS |
| Bluetooth persistence | `bluetooth.service` reported enabled | PASS |
| Wake-on-LAN persistence | `arch-hyprland-desktop-wol.service` reported enabled | PASS |
| NIC WOL capability/configuration | `Supports Wake-on: pumbg`; `Wake-on: g` | PASS |
| Allowlisted data volume | Explicitly allowlisted ext4 volume mounted; fstab verification reported no errors or warnings | PASS |

## Outstanding acceptance gate

- **External magic-packet wake test:** Not yet performed. The NIC supports magic-packet wake and is configured for it, but successful wake from a second device has not been demonstrated. This test may require a deliberate sleep or shutdown transition; no such transition is authorized by this record.
- **Clean-install validation:** Tracked under M1.1, not waived by this hardware record.
- **OpenGL and VA-API:** The collector did not have `glxinfo` or `vainfo` available, so those optional capability reports remain unverified. Vulkan enumeration is confirmed.

## Safety and evidence boundaries

- The hardware collector is read-only. It does not install packages, send network packets, change WOL, restart services, alter display/audio settings, or inspect storage.
- No external WOL packet was sent and no power-state transition was performed.
- The protected `/mnt/storage` location was not inspected or modified.
- Audio playback and microphone capture are user-confirmed functional tests, not inferred from device enumeration.
- Device identifiers, network addresses and storage UUIDs are intentionally omitted from this public record.

## Exit decision

M2 remains **in progress** until an external magic-packet wake test is completed and recorded. The remaining evidence is narrowly scoped; GPU/Vulkan, display, keyboard, functional audio playback/capture, network link, allowlisted volume mount and WOL configuration/persistence have been confirmed.
