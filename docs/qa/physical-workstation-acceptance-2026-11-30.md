# Physical Workstation Acceptance — 2026-11-30

**Project branch used as the documentation baseline:** `m4/control-center-alpha.62`  
**Record type:** User-reported physical-host evidence  
**Acceptance scope:** Current Arch Linux + Hyprland workstation configuration  
**Overall status:** Partial physical acceptance; this record does not declare a production-ready release.

## Host baseline

| Area | Observed result |
|---|---|
| Session | Wayland / Hyprland 0.57.2 |
| Display | AOC Q27G2SG4, DP-2, 2560×1440 at 155 Hz, scale 1 |
| CPU | AMD Ryzen 5 7600X |
| Discrete GPU | AMD Radeon RX 6750 XT (Navi 22), kernel driver `amdgpu` |
| Integrated GPU | AMD Radeon 610M (Raphael), kernel driver `amdgpu` |
| Graphics API | Vulkan 1.4.363; RADV enumerated discrete and integrated AMD devices |
| Kernel observed in VA-API report | 7.3.6-arch1-2 |
| Audio | PipeWire 1.6.12 and WirePlumber active |
| Network | NetworkManager connected; wired interface active |
| Time | Brazil/East (UTC−03:00), system clock synchronized, NTP active |

## Display and graphics evidence

- Hyprland reported DP-2 active at 2560×1440, 155.000 Hz, scale 1.
- Both Radeon GPUs were bound to `amdgpu`.
- `vulkaninfo --summary` enumerated the RX 6750 XT and integrated Radeon device through RADV.
- Installed 32-bit graphics packages were `lib32-mesa` and `lib32-vulkan-radeon`.
- `vainfo` identified Mesa Gallium 26.3.1 for the RX 6750 XT (radeonsi/Navi22). The reported profiles included H.264 and HEVC decode/encode, VP9 decode and AV1 decode. No AV1 encode entry was reported.

## Audio evidence

- PipeWire, PipeWire Pulse and WirePlumber were observed active in the session.
- The H510-PRO Wireless headset playback sink and mono microphone source were exposed by PipeWire.
- Direct ALSA capture from `hw:0,0` completed for five seconds at 48 kHz, mono, signed 16-bit PCM.
- FFmpeg volume analysis of that recording reported mean volume −20.3 dB and maximum −2.4 dB, demonstrating non-silent captured signal.
- The PCM2902 USB audio codec remains a separate audio device/interface and must not be confused with the H510 headset.
- EasyEffects is installed. Its startup command was added to the existing `hyprland.start` callback after the Waybar launch. A new-session launch test is still required before marking automatic startup accepted.

## Desktop components

Observed installed components:

- Hyprland 0.57.2
- Waybar 0.16.0
- Kitty 0.51.1
- Thunar 4.20.10
- Fuzzel 1.15.0
- Hyprlock 0.9.7
- SwayNC 0.12.6
- Awww 0.12.1 (the installed Arch package provides the `awww` wallpaper command)

The following were not installed at the time of the package query: Hypridle, Wofi, Mako and Hyprpaper. Hypridle is intentionally not required: the workstation requirement is no automatic screen blanking or inactivity locking. Hyprlock is available for manual locking.

The existing Hyprland Lua configuration targets DP-2 at 2560×1440@155, uses US International keyboard input, and starts Waybar from the `hyprland.start` event. EasyEffects was appended to that same startup callback. Do not replace this configuration with a generated `hyprland.conf`.

## Applications and package evidence

The workstation's fixed application manifest declares 15 applications: Firefox, EasyEffects, qpwgraph, Guitarix, Calf plugins, Steam, 32-bit Mesa/RADV support, RPCS3, Prism Launcher, Heroic Games Launcher, Discord, Spotify, Whatsie and REAPER.

The host confirmed these native packages were installed at the time of the check: Firefox, EasyEffects, qpwgraph, Guitarix, Calf, `lib32-mesa`, `lib32-vulkan-radeon`, Steam, Prism Launcher, Spotify Launcher and REAPER. The supplied transcript did not include the completed Flatpak application listing, so Flatpak installation state is not certified by this record.

Additional diagnostic/runtime utilities installed during acceptance:
- `alsa-utils` — provides `arecord` and ALSA mixer inspection tools.
- `libva-utils` — provides `vainfo`.

Desktop components installed during this session:
- `hyprlock`
- `swaync`
- `awww`

These packages were observed on the workstation and are included in the Alpha.70 fixed base manifest. The integration adds regression coverage and is subject to physical-runner repository/preflight validation. A separate clean-install rehearsal is still required to prove the installer reproduces this package state.

## Storage and safety

- The existing ext4 SATA volume was mounted at `/mnt/SSD SATA` using its existing filesystem; no formatting or partitioning was performed.
- The persistent fstab entry uses the filesystem UUID and escaped space in the mount path.
- `/mnt/SSD SATA/Wallpapers Sun` was created and verified to reside on that mounted volume.
- The protected `/mnt/storage` path is explicitly out of scope and must never be accessed or modified by installer, diagnostics, acceptance or wallpaper workflows.
- No disk formatting, repartitioning or automatic reboot is authorized by this record.

## Network, Wake-on-LAN and clock

- NetworkManager reported connected with full connectivity; wired Ethernet was active.
- `ethtool` reported NIC Wake-on-LAN support `pumbg` and current mode `g` (magic packet).
- `arch-hyprland-desktop-wol.service` was enabled.
- At the time of this original inventory, external wake had not yet been demonstrated. The user subsequently confirmed successful Wake-on-LAN operation on 2026-11-30; see the updated M2 hardware acceptance record.
- System time was synchronized with NTP in Brazil/East; RTC was configured in UTC.

## Remaining acceptance work

1. Verify EasyEffects actually launches in a fresh Hyprland session.
2. Verify the Flatpak applications individually and capture their origin/installation scope.
3. Complete a separate clean-install rehearsal and verify that the Alpha.70 base manifest reproduces the five additional packages.
4. Validate wallpaper engine behavior and integration without touching `/mnt/storage`.
5. Retain the no-auto-lock/no-screen-off policy; do not enable Hypridle or another idle daemon by default.
6. Revalidate the hardware report after the OS reinstall; external Wake-on-LAN was subsequently confirmed working by the user.

## Evidence and privacy

This record is based on command output supplied by the workstation operator on 2026-11-30. It deliberately omits filesystem UUIDs, serial numbers, MAC/IP addresses, usernames and private paths beyond the explicitly relevant mount paths. It is not a substitute for automated clean-install acceptance or a complete M2 exit review.


## Installer integration follow-up — 2026-11-30

The five additional packages verified on the physical host are now included in the Alpha.70 `manifests/base.txt` update:

- `hyprlock` — manual screen locking only.
- `swaync` — notification center.
- `awww` — wallpaper daemon/client package selected by the host's Arch repositories.
- `alsa-utils` — ALSA capture and mixer diagnostics.
- `libva-utils` — VA-API capability inspection.

Regression tests assert that all five remain in the fixed base set, that `hypridle` is not included, and that the plan-only base installer lists the additions without changing the host. The existing Physical CI workflow already targets the M4 integration branch.

This is source integration, not yet clean-install proof. Official repository availability, full automated tests and the next live-host acceptance must pass before claiming that a fresh installation reproduces the additions. No idle daemon is enabled by this change. The existing no-screen-off/no-inactivity-lock policy remains mandatory.


## Wake-on-LAN confirmation — 2026-11-30

After the original inventory above, the user confirmed that Wake-on-LAN successfully wakes the workstation from another device. The earlier open WOL item is therefore closed in the current M2 acceptance record. This update is operator-reported evidence; it does not add a packet trace or independently collected power-state telemetry.

## Follow-up inventory reconciliation — 2026-11-30

This report preserves the operator-supplied host observations above. A read-only Pacman inventory on the active self-hosted runner initially found five proposed Alpha.70 base packages missing. The operator then installed `alsa-utils`, `awww`, `hyprlock`, `libva-utils` and `swaync` from official Arch repositories, with the required dependencies `gtk4-layer-shell` and `libgee`. Physical CI #310 subsequently verified all 40 base packages installed and none classified as foreign; it also verified all 11 native applications and all 4 Flathub applications from approved sources. This reconciles the earlier report with the current live-host evidence.

The user-facing desktop policy remains unchanged: `hyprlock` is manual-only, `hypridle` remains excluded, and no automatic screen blanking or inactivity lock is introduced. Wallpaper integration remains separate; the protected `/mnt/storage` path was not accessed. A separate clean-install rehearsal and application runtime checks remain pending.
