# Fresh Physical Clean-Install Package Acceptance — 2026-11-30

**Project version:** 0.1.0-alpha.71  
**Target:** Owner's reference Arch Linux + Hyprland workstation, after OS reinstallation  
**Evidence type:** Operator-supplied terminal transcript  
**Result:** PASS — clean-install package/source acceptance

## Installation execution

The operator cloned the integrated project branch `m4/control-center-alpha.62`, ran manifest validation and the unified installer's plan-only preview, then explicitly confirmed `bash install.sh --apply`.

The installer reported successful completion of all nine transaction stages:

1. Application preflight
2. Private pre-change package inventory
3. Sudo authorization
4. Base system upgrade and package installation
5. Complete workstation application set
6. Magic-packet Wake-on-LAN configuration
7. Explicitly allowlisted SATA data mount
8. Core desktop services
9. Transactional Hyprland configuration deployment

The 40-package official-Arch base manifest was reconciled. Seven packages/dependencies were installed in the base transaction: `alsa-utils`, `awww`, `hyprlock`, `libva-utils`, `swaync`, `gtk4-layer-shell` and `libgee`. The remaining declared base packages were already present.

All 15 fixed workstation applications were found installed and passed preflight from approved sources: 11 official native packages and 4 Flathub applications. No application subset or profile was selected. Because the applications were already present, the installer correctly skipped duplicate installation.

## Read-only post-install acceptance

The operator then ran:

```bash
python scripts/ci/host_m1_complete_acceptance.py
```

All acceptance checks passed:

- Normal, non-root Arch desktop user.
- Pacman repositories restricted to official `core`, `extra` and `multilib`.
- All 40 declared base packages installed and none classified as foreign.
- All 15 applications installed from approved sources (11 native + 4 Flathub).
- Base, application and unified-installer dry-runs remained plan-only.

The checker explicitly reported that it launched no applications, made no package/repository/service/mount/boot/desktop changes, wrote no files and did not access `/mnt/storage`.

## Storage, services and configuration

The operator supplied a machine-local allowlist entry for the existing Kingston SATA ext4 filesystem. During installation, the mount validation resolved the recorded UUID to the SATA partition, confirmed ext4, validated the fstab entry and reported the volume mounted and persisted at `/mnt/SSD SATA`. No formatting or repartitioning occurred.

The installer configured magic-packet Wake-on-LAN for `enp8s0`, enabled NetworkManager, Bluetooth and SDDM for the next boot (without starting/stopping services in the current session), deployed the project Hyprland Lua configuration through its backup/rollback transaction, and installed the read-only Control Center desktop entry. No reboot was initiated.

The transcript includes a temporary `findmnt --verify` warning immediately after the fstab update that systemd still had the old version loaded; the installer subsequently invoked `systemctl daemon-reload` and reported the mount persisted. A separate post-install mount verification is still useful.

## Remaining evidence

This record closes the **single clean physical installation and package/source acceptance run**. It does not claim that every graphical application launches or that every application integration works.

Still required:

- Individual GUI launch checks for the 15 applications.
- EasyEffects, qpwgraph, Guitarix, Calf and REAPER PipeWire/JACK integration.
- Steam, RPCS3, Prism Launcher and Heroic runtime checks.
- Audio output and microphone capture reconfirmation on the new installation.
- Display, keyboard, GPU/Vulkan/VA-API and manual-lock checks on the new installation.
- Re-register the restricted self-hosted runner with a fresh token after recreating its hardened service account and systemd sandbox.
- Keep external-device Wake-on-LAN and dedicated OpenGL renderer evidence as separate M2 gates.

The no-automatic-screen-off/no-inactivity-lock requirement remains unchanged: `hypridle` is not part of the manifest. The protected `/mnt/storage` location remains fully excluded.

## Acceptance decision

**M1/M1.1 clean-install package/source gate: PASS (one physical run, 2026-11-30).**  
**M1/M1.1 application runtime gate: IN PROGRESS.**  
This is alpha evidence, not a production-release declaration.


## GUI smoke-test update — 2026-11-30

The operator confirmed that the deployed Hyprland configuration reloaded and the Arch Hyprland Control Center opened correctly from the fresh installation. This verifies the Control Center launch path on the new system. It does not substitute for the 15 individual application launch/integration checks, which remain in progress.


## Subsequent M5 base-package follow-up — 2026-11-30

The first complete Physical CI run after runner recovery passed manifest validation, all **259 automated tests**, application-source preflight, shell syntax, project-update journal checks, Control Center deployment dry-run and installer dry-runs. The final read-only live-host package check reported two packages from the updated 43-package base manifest missing on the workstation: `qt5ct` and `qt6ct`.

Both are official Arch `extra` repository packages. They provide the Qt 5 and Qt 6 configuration utilities used by the project's supported Qt appearance integration. This is a later M5 baseline extension beyond the 40-package manifest accepted on 2026-11-30; the original clean-install result remains historically accurate for that earlier manifest.

The CI check did not install packages or modify the workstation. The host package/source acceptance remains open until the owner installs the two declared official packages and the read-only Physical CI check passes. The protected `/mnt/storage` path was not accessed.
