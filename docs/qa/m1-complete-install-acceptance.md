# M1/M1.1 Application Acceptance — Ouroboros 1.0.0

## Current manifest update — 2026-12-05

RPCS3 has been removed from Ouroboros' fixed workstation manifest, installer, and required acceptance checks. The historical RPCS3 launch result below is retained as evidence for the earlier release and is not part of current installation or acceptance. The owner-approved Image Viewer (`imv`) integration adds the sixteenth application, bringing the current set to 13 official native Arch packages and 3 Flathub fallbacks. Runtime verification of opening an image and navigating its containing folder remains pending application of this update on the physical workstation.

## Purpose

The M1 acceptance suite includes a strict, read-only post-install acceptance check for the one fixed workstation application set. It closes an evidence gap in the earlier source preflight: finding packages in official repositories is not the same as proving that all declared applications were installed.

Run the check only after the complete installer has finished on a freshly installed physical Arch system (the reference workstation may be reused after the owner performs the OS reinstall):

    python scripts/ci/host_m1_complete_acceptance.py

The check requires a normal, non-root Arch desktop user and verifies the current fixed application set (updated 2026-12-05: 16 applications, 13 official native packages and 3 Flathub fallbacks):

1. Every package in the declared base manifest is installed and is not classified as foreign.
2. Only official Pacman repositories (core, extra and multilib) are enabled.
3. The current application manifest contains exactly 16 entries: 13 official native packages and 3 Flathub fallbacks.
4. All 13 native application packages are installed, available from their declared official repositories, and not classified as foreign.
5. All 3 fallback applications are installed system-wide from the canonical Flathub remote, with Flathub reported as each application's origin.
6. The base, application and unified-installer dry-runs still succeed without applying changes.

The check does not install or remove packages, upgrade Arch, add a Flatpak remote, change services, modify configuration, write files, launch applications, or inspect storage. It does not traverse or access /mnt/storage.

## Important distinction

This checker proves installed-package completeness and declared source provenance. It does not prove that every application starts, authenticates, plays media, connects to audio devices, or runs a game successfully. Those are separate runtime checks below.

Do not run install.sh --apply on the active workstation to imitate a clean install. The reference physical workstation may serve as the clean-install target after required personal data is backed up, the NVMe OS target is positively identified, and the separate SATA data disk is preserved. This is an owner-performed destructive OS reinstall; project scripts do not partition, format or perform it. `/mnt/storage` remains completely out of scope. The current self-hosted runner will be removed during reinstallation and must be registered again afterwards. Follow [the clean-reinstall rehearsal](clean-reinstall-rehearsal.md) before beginning.

## Application launch and integration checklist

Complete these checks in the graphical session after the read-only package acceptance passes. Do not record passwords, QR codes, tokens, private library paths or account details.

| Application | Runtime check |
|---|---|
| Hyprshot | **PASS — owner confirmed active-monitor, active-window and region shortcuts work and captures save correctly (2026-12-03).**
| Image Viewer | **PENDING — verify double-click launch from Thunar and next/previous navigation through the containing folder after applying this update.** |
| Firefox | **PASS — operator confirmed it runs normally on 2026-11-30** |
| EasyEffects | **PASS — operator confirmed it opens and works with the active audio setup on 2026-11-30** |
| qpwgraph | **PASS — operator confirmed it opens and displays the audio graph on 2026-11-30** |
| Guitarix | **PASS — operator confirmed it opens and works using `guitarix-pwjack` on 2026-11-30** |
| Calf plugins | **PASS — operator confirmed Calf plugins appear in REAPER's FX browser on 2026-11-30** |
| Steam | **PASS — Steam opens and detects the SSD library (2026-11-30); AMD Vulkan passed on 2026-12-02 with the RX 6750 XT using RADV/Mesa 26.3.1 (Vulkan 1.4.363), and the owner confirmed an already-installed game launches and works (2026-12-02)** |
| RPCS3 | **Historical PASS — confirmed 2026-11-30 under the previous manifest; no longer installed or managed by Ouroboros as of 2026-12-04** |
| Prism Launcher | **PASS — operator confirmed the main window opens normally on 2026-11-30** |
| Heroic Games Launcher | **PASS — operator confirmed it opens and works normally on 2026-11-30** |
| Discord | **PASS — operator confirmed it opens normally on 2026-11-30**; voice testing is separate |
| Spotify | **PASS — owner confirmed the application works and music playback is audible on the selected output (2026-12-03).** |
| Whatsie | **PASS — operator confirmed it opens and works normally on 2026-11-30** |
| REAPER | **PASS — owner confirmed successful recording and playback through the selected output (2026-12-03).** |

### Steam — AMD Vulkan and game launch

1. Open Steam from the desktop launcher and confirm the existing SSD library and its installed games remain visible. Do not add, move, format or repair a library.
2. In a terminal, run the read-only Vulkan summary:
   
   ```bash
   vulkaninfo --summary
   ```
   
   Confirm the AMD Radeon RX 6750 XT is listed with the RADV Mesa driver. A second integrated GPU may also be listed; do not treat that alone as a failure. Arch's Vulkan guidance uses `vulkaninfo` and the detected GPU to verify hardware Vulkan availability.
3. Launch one game that is already installed in the SSD library. Confirm that the game window renders beyond its splash/launcher, reaches a usable menu or gameplay, accepts input, and produces audio. Exit normally.
4. Record the game title and whether it launched. Do not install a new game, change Steam library locations, or alter compatibility/runtime settings for this acceptance. A Vulkan summary alone is not a game-launch pass; the real game launch is required to exercise Steam's 32-bit driver/runtime path.

Expected package foundation: `multilib/lib32-mesa`, `multilib/lib32-vulkan-radeon`, `multilib/steam`, `extra/vulkan-radeon`, and `extra/vulkan-tools`. These are already part of the fixed manifest/base; do not reinstall them just for this check.

Owner-operated Vulkan check — 2026-12-02:

- `vulkaninfo --summary` completed successfully.
- Discrete GPU: AMD Radeon RX 6750 XT (RADV NAVI22), `DRIVER_ID_MESA_RADV`, driver RADV, Mesa 26.3.1, Vulkan API 1.4.363.
- Integrated GPU: AMD Ryzen 5 7600X Raphael, also detected using RADV.
- This passes the hardware Vulkan detection check. It does not by itself validate Steam's 32-bit runtime or a game's rendering/input/audio; launching an already-installed game remains required.


### REAPER — PipeWire/JACK audio record and playback

1. Open REAPER from the desktop launcher.
2. Open **Options → Preferences → Audio → Device** and select **JACK** as the audio system. The shipped `extra/pipewire-jack` package provides PipeWire's JACK-compatible server interface; REAPER supports JACK on Linux. Do not start a separate `jackd` server or restart PipeWire.
3. Confirm the intended input and output devices/channels appear. Select the input you actually use (for example, the connected USB audio interface) and the intended playback output.
4. Create a disposable empty test project outside your existing music/project folders. Insert one track, arm it, select the test input, and record 5–10 seconds of voice or instrument. Confirm the track's input meter responds while recording.
5. Stop, play the recorded take, and confirm you can hear it through the selected output without dropouts or a device/backend error. Then close the test project; do not overwrite an existing REAPER project or media file.
6. Record the selected audio system and whether input metering, recording, playback and output all passed. If JACK is absent or cannot connect to PipeWire, stop and report the exact visible error; do not change services or install another audio server.

The `pw-jack` wrapper is a supported PipeWire utility for launching a JACK client against PipeWire when a wrapper is needed; it should not be necessary to create a second JACK server. Do not use it as a reason to change the system-wide audio configuration during acceptance.

Also verify that normal desktop launchers are present, the intended output and microphone work, and PipeWire/JACK applications do not conflict. Game/account authentication is not required merely to prove that an application launches.

Record each result and date in the physical acceptance evidence. A failed launch or integration check blocks M1/M1.1 completion for that application until the issue is corrected and the check is repeated.

## Acceptance status — 2026-11-30

**Clean physical installation and package/source acceptance: PASS.** The owner reinstalled Arch on the reference physical workstation, ran the complete unified installer, and the read-only checker reported all 40 base packages and all 15 applications installed from approved sources. The operator-supplied evidence is recorded in [Fresh Physical Clean-Install Package Acceptance](clean-install-package-acceptance-2026-11-30.md).

**Historical application runtime status on 2026-11-30: IN PROGRESS.** The owner subsequently completed the graphical runtime checks and confirmed on 2026-12-03 that all installed applications work. The final owner-operated runtime acceptance is recorded below. CI/package-source validation remains distinct from live application behavior.


### Owner-operated REAPER audio acceptance — 2026-12-02

- The owner confirmed that REAPER is successfully recording audio on the physical workstation and explicitly accepted this runtime step as complete.
- This closes the owner-accepted REAPER runtime gate. Playback was not separately reported and is therefore not claimed as an independently verified test.

## Final owner-operated runtime acceptance — 2026-12-03

The owner completed the remaining M1 application runtime checks on the physical workstation and confirmed that **all installed applications work correctly**.

- Hyprshot: active-monitor, active-window and region shortcuts work; screenshots save correctly.
- REAPER: recording and playback both work through the selected audio output.
- Spotify: audio playback works.
- The owner explicitly confirmed the complete installed application set is working. This closes the outstanding application runtime checks recorded in the earlier historical sections above.

**M1/M1.1 owner runtime acceptance: PASS.** This is owner-reported live runtime evidence, separate from package/source CI and the historical clean-install package record.
