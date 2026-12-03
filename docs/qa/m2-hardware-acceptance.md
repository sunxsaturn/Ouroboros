# M2 — Physical Hardware Acceptance Record

**Original record:** 0.1.0-alpha.15; updated 2026-11-30 under Alpha.70  
**Acceptance state:** In progress; configuration and functional checks are recorded. User confirmed successful Wake-on-LAN operation on 2026-11-30; dedicated OpenGL evidence and post-reinstall hardware revalidation remain.

## Verified on the physical workstation

| Area | Evidence | Result |
|---|---|---|
| Desktop session | User confirmed successful boot into the Hyprland desktop with SDDM, Waybar and Kitty available | PASS |
| GPU and Vulkan | RX 6750 XT discrete GPU and Radeon 610M integrated GPU bound to `amdgpu`; RADV Vulkan summary enumerated both | PASS |
| Display | AOC Q27G2SG4 on DP-2; active Hyprland output at 2560×1440, 155 Hz, scale 1 | PASS |
| Keyboard | System and attached keyboards report US International with dead keys | PASS |
| Audio playback | User confirmed audible H510-PRO headset playback | PASS |
| Audio capture | PipeWire exposed H510-PRO mono capture; a five-second 48 kHz ALSA capture produced non-silent signal; user confirmed live microphone recording | PASS |
| Audio services | PipeWire and WirePlumber user services active | PASS |
| Wired network | NetworkManager connected; wired Ethernet active; 1 Gb/s full duplex reported | PASS |
| Bluetooth persistence | `bluetooth.service` reported enabled | PASS |
| Wake-on-LAN persistence | `arch-hyprland-desktop-wol.service` reported enabled | PASS |
| External Wake-on-LAN | User confirmed that wake from another device works on 2026-11-30 | PASS |
| NIC WOL capability/configuration | `Supports Wake-on: pumbg`; `Wake-on: g` | PASS |
| Allowlisted data volume | Explicitly allowlisted ext4 volume mounted; fstab verification reported no errors or warnings | PASS |


## Outstanding acceptance gate

- **Clean-install validation:** Tracked under M1.1, not waived by this hardware record.
- **OpenGL:** A dedicated `glxinfo` renderer report was not supplied and remains unverified. **VA-API:** Subsequently confirmed on 2026-11-30 using `vainfo`; the RX 6750 XT exposed the reported H.264/HEVC decode/encode, VP9 decode and AV1 decode profiles. AV1 encode was not reported.

## Safety and evidence boundaries

- The hardware collector is read-only. It does not install packages, send network packets, change WOL, restart services, alter display/audio settings, or inspect storage.
- The user confirmed that Wake-on-LAN works. This record does not claim an independently collected packet trace.
- The protected `/mnt/storage` location was not inspected or modified.
- Audio playback and microphone capture are user-confirmed functional tests, not inferred from device enumeration.
- Device identifiers, network addresses and storage UUIDs are intentionally omitted from this public record.

## Alpha.70 package baseline update — 2026-11-30

A separate `vainfo` run reported Mesa Gallium on the RX 6750 XT with H.264/HEVC decode and encode, VP9 decode and AV1 decode profiles; AV1 encode was not reported. This supplies VA-API evidence that was missing from the earlier record. A dedicated `glxinfo` renderer report remains outstanding.

The Alpha.70 fixed official-Arch base manifest adds five target packages: `hyprlock`, `swaync`, `awww`, `alsa-utils` and `libva-utils`. They provide manual locking, notifications, wallpaper control, ALSA diagnostics and VA-API diagnostics. `hypridle` remains deliberately excluded to preserve the no-automatic-screen-off/no-inactivity-lock requirement.

After the operator installed these five packages and their dependencies, Physical CI #310 passed the read-only live-host check: all 40 base packages are installed and none is classified as foreign; all 11 native applications are installed from their declared official repositories; and all 4 Flathub fallbacks are installed from the canonical Flathub remote. No package changes were made by CI. This confirms live-host package/source alignment but does not replace a separate clean-install rehearsal or app-by-app runtime compatibility; M1/M1.1 remain open.

The protected `/mnt/storage` path remains out of scope. The existing SATA wallpaper volume is not automatically rediscovered or modified by this package change.

## Exit decision

M2 remains **in progress** for a dedicated OpenGL renderer report and post-reinstall hardware revalidation. Wake-on-LAN is confirmed working by the user on 2026-11-30. GPU/Vulkan, display, keyboard, functional audio playback/capture, network link, allowlisted volume mount and WOL configuration/persistence have been confirmed in the recorded evidence.

## Final owner-operated hardware acceptance — 2026-12-03

The owner confirmed the previously outstanding checks on the physical workstation:

- OpenGL renderer: confirmed using the discrete RX 6750 XT.
- Hardware video acceleration: encoding and decoding, including AV1, confirmed working.
- Post-reinstall hardware revalidation: graphics, audio, network and hardware integrations were rechecked and confirmed working.
- Full reboot: SDDM, Hyprland, Waybar, wallpaper rotation and audio all started and worked correctly.

**M2 owner acceptance: PASS.** These are owner-confirmed runtime results; this record does not claim independently collected command output beyond the evidence already cited in earlier sections.
