# Arch Hyprland Desktop

A reliability-first, reproducible Arch Linux + Hyprland desktop. **GitHub is the source of truth.**

> **Status:** `0.1.0-alpha.62` — M0 is established. M1/M1.1 has one fixed complete-workstation application set: all 15 declared applications are selected automatically, with no profile selector or optional app groups. Alpha.61 validation passed on the accepted branch head: 177/177 tests, manifest validation, and read-only live M1 host acceptance (33 base packages and 11 native targets). Clean-install repeatability and actual application compatibility remain open. M2 physical evidence confirms GPU/Vulkan, display, US International keyboard, audio playback/capture, network, allowlisted volume mounting and persistent WOL configuration; external magic-packet wake remains open. M3's defined backup, recovery, diagnostics, private inventory, journal and configuration-transaction scope passed the consolidated read-only live-desktop acceptance on this branch; whole-system rollback and privileged apply paths are not claimed. M4 Alpha.62 adds a read-only GTK4 Control Center foundation; automated tests (191/191), live read-only backend check (12 status items), and Physical CI #216 have passed; GUI-session/accessibility validation remains pending. This alpha is not a production release.

## Package delivery policy

**Priority 1 — native official Arch packages. Priority 2 — Flatpak from Flathub. AUR is never permitted.**

For every application, the installer prefers a package in the official Arch repositories. Flathub is used only when no suitable official native package is available. It never falls back to the AUR. No AUR helper, PKGBUILD, build-from-AUR workflow or third-party native repository is allowed.

Stable Firefox is installed natively as `firefox`. Native packages are pinned to official Arch repositories: Firefox, EasyEffects, qpwgraph, Guitarix, Calf plugins, Steam, Prism Launcher, Spotify (via the official `spotify-launcher`) and REAPER. RPCS3, Discord, Whatsie and Heroic currently use Flathub as fallback applications. The manifest is explicit: `source = "official"` or `source = "flatpak"`; any other source, including `aur`, is rejected.

Native application packages are installed with repository-qualified `pacman` targets from explicitly allowed official repositories (`core`, `extra`, `multilib`); third-party repositories cannot supply these packages. The single fixed workstation set includes Steam plus `lib32-mesa` and `lib32-vulkan-radeon` for AMD 32-bit graphics. The installer blocks if multilib is not enabled and never edits pacman.conf. The base audio stack includes official `pipewire-jack` for native Guitarix/REAPER integration. Flatpak itself is installed from official Arch Extra for the declared fallback applications. The installer prepares and verifies all Flathub fallbacks before starting native application installation. Flathub is the sole Flatpak remote. App IDs and optional branches are fixed in the manifest; arbitrary remotes, IDs, URLs and install scripts are rejected. The project does not silently widen sandbox permissions.

## Quick installation

On a clean Arch installation, paste this as one command:

```bash
sudo pacman -S --needed extra/git core/python && git clone --depth=1 https://github.com/sunxsaturn/arch-hyprland-desktop.git "$HOME/arch-hyprland-desktop" && cd "$HOME/arch-hyprland-desktop" && bash install.sh --apply
```

The installer has exactly one fixed application set. It installs every application in the manifest on every normal installation; there are no smaller profiles, optional application groups or `--profile` selector.

## Complete workstation application set

The fixed set includes all of the following:

| Application | Delivery |
|---|---|
| Firefox stable | Official Arch: `firefox` |
| EasyEffects, qpwgraph, Guitarix, Calf plugins | Official Arch |
| Steam and AMD 32-bit Mesa/RADV support | Official Arch `multilib` |
| Prism Launcher | Official Arch |
| REAPER and Spotify launcher | Official Arch |
| RPCS3, Heroic Games Launcher, Discord, Whatsie | Flathub fallback |

Native official packages are preflighted and installed first. The installer then installs Flatpak from official Arch Extra as needed, configures the one approved Flathub remote, validates all four fallback references, and installs the fallbacks. AUR is never used.

### Source mapping

| Application | Preferred package/source |
|---|---|
| Firefox stable | Official Arch: `firefox` |
| EasyEffects | Official Arch: `easyeffects` |
| qpwgraph | Official Arch: `qpwgraph` |
| Guitarix | Official Arch: `guitarix` |
| Calf plugins | Official Arch: `calf` |
| Steam | Official Arch: `steam` (requires multilib) |
| RPCS3 | Flathub fallback: `net.rpcs3.RPCS3` |
| Prism Launcher | Official Arch: `prismlauncher` |
| REAPER | Official Arch: `reaper` |
| Heroic Games Launcher | Flathub fallback: `com.heroicgameslauncher.hgl` |
| Discord | Flathub fallback: `com.discordapp.Discord` |
| Spotify | Official Arch: `spotify-launcher` |
| Whatsie | Flathub fallback: `com.ktechpit.whatsie` |

## Control Center and System Manager (Alpha.62)

A native GTK4, read-only Control Center is available from the repository root:

```bash
python scripts/control_center/app.py
```

It provides Overview, Desktop, Hardware, System Manager and Recovery pages. The CLI-only safety checks are `--dry-run` and `--check`. The UI refuses root execution and exposes no privileged or state-changing action. See [the M4 design and security boundary](docs/m4-control-center.md).

## Backup and recovery (initial M3 foundation)

The maintenance tool snapshots only the project-managed Hyprland Lua configuration, stores snapshots under `~/.local/share/arch-hyprland-desktop/backups`, and verifies SHA-256 checksums. It never runs with `sudo`. Restore is plan-only by default; `--apply` is required to write the allowlisted file. See [M3 backup and recovery](docs/maintenance/m3-backup-recovery.md) and [M2 hardware acceptance](docs/qa/m2-hardware-acceptance.md). This initial tool is not a whole-system backup and does not back up packages, secrets, application data, system configuration or external volumes.

## Current physical workstation evidence (2026-11-30)

The latest user-reported host verification is recorded separately in [Physical Workstation Acceptance — 2026-11-30](docs/qa/physical-workstation-acceptance-2026-11-30.md). It documents the active Hyprland/display/GPU baseline, Vulkan and VA-API capabilities, PipeWire and headset capture evidence, desktop components installed during setup, the fixed application set, SATA wallpaper volume, network/WOL and clock status. The five additional host-verified packages (Hyprlock, SwayNC, Awww, ALSA utilities and VA-API utilities) have now been added to the fixed base package manifest with regression coverage; clean-install validation and current-host acceptance remain outstanding. The protected `/mnt/storage` location remains strictly out of scope.

## Recovery validation (alpha.17)

Alpha.17 adds adversarial manifest/payload tests, failed-restore rollback coverage and a best-effort diagnostics redactor. See [the recovery drill matrix](docs/maintenance/m3-backup-recovery.md). These additions do not declare M3 complete.

## Local diagnostics

Run `make diagnostics` to print a small, allowlisted, best-effort-redacted report for troubleshooting. It is not saved or uploaded automatically. Review the output before sharing. See [M3 backup, recovery and diagnostics](docs/maintenance/m3-backup-recovery.md) for the collection limits.

## Alpha.57 — read-only diagnostics and package inventory

The real-host acceptance script is designed for the active Arch desktop user's terminal. It runs the allowlisted diagnostics collector with output captured in memory, checks its expected sections and re-applies the best-effort redactor as a safety check. Diagnostic output is not written to disk or uploaded.

It then runs the Pacman inventory tool using only `pacman -Q`, `pacman -Qqe` and `pacman -Qm`. One private local JSON inventory is retained under `~/.local/share/arch-hyprland-desktop/inventories`; the directory is mode 0700 and the file mode 0600. The acceptance checks schema, package rows and aggregate counts without printing package names, versions, report contents or private paths. No package, service, mount or active desktop configuration changes are performed. The protected `/mnt/storage` location is not accessed.

Run automated tests first, then `python scripts/ci/host_readonly_acceptance.py` from the active desktop user's terminal. M3 remains open; no whole-system recovery or stable-release claim is made.

## Project update journal (Alpha.58)

The installer records each project-update phase in a private local journal and captures a Pacman inventory before system changes. Inspect incomplete runs with:

```bash
python scripts/maintenance/project-update-transaction.py --status
```

The journal is an execution record, not a whole-system rollback engine. Package, Flatpak, service and mount changes are not automatically reversed. The Hyprland Lua config is deployed last through its dedicated snapshot/rollback transaction. Alpha.58 automated validation passed (144/144 tests); read-only real-host acceptance is pending.

## Alpha.59 — M3 serialization and consolidated desktop acceptance

Project updates are protected by a private advisory lock, preventing two installer runs from overlapping. A process-level termination drill verifies that the durable phase journal remains inspectable and that the operating-system lock is released after the process exits. The final config-deployment failure path is also verified to remain recorded as a partial failure, with config rollback delegated to the dedicated config transaction.

After all runner tests pass, perform the consolidated, non-destructive M3 desktop acceptance from the active Arch user's terminal:

```bash
python scripts/ci/host_m3_acceptance.py
```

It reuses the existing private safety snapshot and package inventory; it does not create new snapshots, inventories or transaction journals. Diagnostics and the current Pacman inventory remain in memory. Backup verification, restore plan-only, project-update status/dry-run, and config-deployment dry-run are checked together. The script verifies that the active Hyprland config and inspected private artifacts remain unchanged. It never invokes installer or restore `--apply`, changes packages/services/mounts/boot state, or accesses the protected storage location.
