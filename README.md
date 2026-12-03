# Ouroboros

An independent, reliability-first Arch Linux + Hyprland desktop environment. **GitHub is the source of truth.**

**Status: Beta — preparing for the official 1.0.0 release.**
**Current version: `1.0.0-beta.2`.** This is a pre-release version; Ouroboros 1.0.0 stable has not been released.

Ouroboros provides one fixed Arch workstation installation, Hyprland desktop configuration, Settings, Wallpapers and a read-only Control Center. The wallpaper system derives desktop accent colors from the active image and synchronizes them across supported desktop surfaces while preserving the selected Light/Dark mode. The installer prioritizes official Arch packages and uses Flathub only for declared fallbacks; AUR is not used.

**Beta readiness:** M0, M4 and M6 have accepted evidence. M1/M1.1 application runtime acceptance, M2 final hardware evidence and M5 Settings/update completion remain in progress. The M3 recovery foundation has passed its defined checks, while whole-system rollback and privileged apply paths are not claimed. See the [milestone and 1.0.0 release gates](docs/milestones.md).

**Ouroboros naming:** the product name and local install directory are Ouroboros. The GitHub repository still has the historical `arch-hyprland-desktop` slug, and installed app IDs, systemd unit names and user-data paths still use legacy technical identifiers. Those are compatibility interfaces; changing them requires a tested migration rather than a global text replacement. The clone URL below remains the currently valid GitHub URL until the repository itself is renamed in GitHub Settings.
## Installation

On a clean Arch installation, use the currently tested Beta integration branch and run this as one command. The clone destination is named `Ouroboros`:

```bash
sudo pacman -S --needed extra/git core/python && git clone --depth=1 --branch m5/unified-appearance-audio-alpha.74 https://github.com/sunxsaturn/arch-hyprland-desktop.git "$HOME/Ouroboros" && cd "$HOME/Ouroboros" && python scripts/ci/validate_manifest.py && bash install.sh --dry-run && bash install.sh --apply
```

The installer has one fixed complete-workstation application set. It does not offer profiles, subsets or optional application groups. Run `bash install.sh --dry-run` first to inspect the plan. The apply path requires explicit confirmation.

After the owner performs a clean Arch OS installation on the reference physical workstation, run `python scripts/ci/host_m1_complete_acceptance.py` to verify that all 16 applications are installed from their approved sources. This is a read-only post-install package/source check, not an application launch test; see [M1/M1.1 acceptance](docs/qa/m1-complete-install-acceptance.md) and the [clean-reinstall rehearsal](docs/qa/clean-reinstall-rehearsal.md). The project installer does not partition or format disks. Protect personal data and the SATA data drive before reinstalling; `/mnt/storage` remains out of scope.

## Application delivery policy

**Official Arch packages first; Flathub only as a declared fallback; AUR is forbidden.**

All 16 applications in `manifests/applications.toml` are selected on every normal installation. Native packages are pinned to the official `core`, `extra` and `multilib` repositories. Twelve applications use official native packages, including Hyprshot; the four applications without a suitable declared native package use fixed Flathub references. The installer validates repository provenance, Flatpak origin and remotes before package changes. It does not widen sandbox permissions automatically.

See [the complete workstation application set](docs/applications.md).

See [Wallpaper accent coverage and application compatibility](docs/appearance-accent-coverage.md) for the shared portal integration, directly managed applications and known limitations.

## Control Center

Control Center is a native GTK4, read-only application with six pages: Overview, Quick Start, Desktop, Hardware, System Manager and Recovery. Quick Start provides an offline first-session walkthrough for Settings, Wallpapers, the 32 keyboard shortcuts, Hyprshot, read-only status checks and verified configuration snapshots. It launches from the desktop application menu after user-local deployment.

- The layout adapts between one and two status-card columns.
- `Ctrl+1` through `Ctrl+6` navigate the pages; `Ctrl+R` refreshes status.
- Keyboard focus has a visible border.
- Light/dark appearance follows the desktop's GTK system color-scheme preference and updates while the app is open (GTK 4.20+).
- Text uses relative sizing. Optional isolated preview modes are available for light and high-contrast visual review.
- The application is unprivileged and read-only. It provides no package, service, mount, disk, boot or configuration mutation.

The user has accepted the light palette and both dark/high-contrast and light/high-contrast previews on the physical Arch workstation. Screen-reader functionality is not a project requirement.

See [Control Center design, behavior and safety boundaries](docs/m4-control-center.md).

## Settings and Wallpapers

The project has one **Settings** application with KDE-inspired, native Hyprland categories: **Appearance, Network, Waybar, Hyprland, Keybindings, Audio, Notifications, Login Screen and Updates**. It does not install KDE Plasma or pretend to expose Plasma-only modules. Every section has a working page; incomplete subfeatures are marked rather than presented as blank tabs. Supported controls are saved and applied immediately, with validated writes, dated backups and rollback where the backend supports it. There are no Apply buttons. Appearance and audio-device selection change immediately; Waybar and Hyprland editors update live; Notifications rewrites/reloads the managed SwayNC stylesheet; SDDM changes request administrator authorization and take effect at the next greeter start. Network shows NetworkManager devices, Wi-Fi state, nearby access points and saved connection profiles; it activates saved profiles by UUID and never handles or displays passwords. Keybindings is a dedicated searchable, read-only tab for all shipped keyboard shortcuts and mouse gestures. Waybar Studio now manages 16 elements—launcher, workspaces, window title, MPRIS media, CPU, memory, temperature, root-disk usage, network throughput, Bluetooth, audio, notifications/DND, keyboard layout, idle inhibitor and tray—with visibility, zone placement, order presets and custom order. Seven previewable surface themes are available: Capsule, Minimal, Flat, Translucent, Islands, Outline and Compact. They change neutral geometry only; wallpaper-derived accents remain the sole chromatic source. Existing module placement and custom modules are preserved. Clicking the Waybar audio indicator opens an anchored, two-stage volume menu with per-device playback and microphone levels in five-percent increments plus mute/unmute. Scroll over the icon to adjust default playback in five-percent steps; right-click to open the existing device selector. Each device can be selected in Settings and given a persistent friendly name or restored to its hardware name. The mixer uses PipeWire/WirePlumber and does not restart audio services or move active streams. Friendly names appear discreetly in the bar tooltip and selector; renaming never changes PipeWire/WirePlumber node properties. It does not open a separate audio-control window, restart audio services or move active application streams. Advanced Hyprland monitor/input editors remain in development. Updates checks project releases, Arch packages and Flathub apps separately without applying changes. Zsh is deployed as the account default login shell together with a backed-up, offline `~/.zshrc` configuration.

The **Wallpapers** application provides a local folder picker, paginated image previews, immediate first-image application, configurable rotation interval/order, pause/resume, next/previous controls and a user-level systemd timer with awww. On every timed or manual wallpaper change, it extracts a fresh palette from the incoming image and updates GTK3/GTK4, Qt 5/6, Waybar, Fuzzel, SwayNC and Hyprland accents without changing the selected System/Light/Dark mode. The scheduler polls every 15 seconds. Failed wallpaper/palette publication attempts restore the last-known-good image and palette. The application follows the global Light/Dark appearance and uses the current wallpaper as its accent source. The user confirmed Wallpapers is working after deployment on 2026-12-01. The user visually approved the current wallpaper/Waybar rendering on 2026-12-01; the green/teal accents are only the palette extracted from that image, never a permanent theme choice. On 2026-12-01, the owner confirmed that a manual wallpaper change updates visible accents across Waybar, GTK, Fuzzel, SwayNC, Hyprland and Kitty without changing the Light/Dark mode, and that automatic rotation updates wallpaper-derived accents in sync. The exact configured interval and number of observed cycles were not recorded. It scans only the selected folder; there is no online search, discovery or automatic acquisition.

The existing Control Center remains read-only. See [M5 Settings and desktop customization](docs/m5-visual-customization.md) and [M6 Wallpaper system](docs/m6-wallpaper-system.md).

## Screenshots

Hyprshot is included in every complete workstation installation. **Print Screen** captures the active monitor; **Super + Print Screen** captures the active window; **Super + Shift + Print Screen** opens interactive region selection. Screenshots are saved in the Pictures directory and copied to the clipboard. Hyprshot uses Grim as an automatically installed runtime dependency, so Grim remains present underneath the Hyprshot workflow.

## System and storage safety

The installer does not partition, format, repair or guess disks. Persistent data mounts are configured only from a machine-local UUID allowlist. The protected path `/mnt/storage` is never read, traversed, mounted or modified by project operations.

The Hyprland deployment target is the single Lua configuration, `config/hyprland/hyprland.lua`. The deployer uses a dry-run by default, backs up an existing regular file before replacement, rejects symlinks and refuses any destination under `/mnt/storage`.

## Backup, recovery and diagnostics

The M3 tooling creates private, checksummed snapshots of the project-managed Hyprland Lua configuration, supports explicit restore, records interrupted restore intent, and exposes a private project-update journal. Diagnostics are allowlisted, bounded and best-effort redacted; reports are not saved or uploaded automatically.

This is not a whole-system backup or rollback engine. Package transactions, Flatpak changes, services, mounts, boot state and system upgrades are not automatically reversed.

See [M3 backup, recovery and diagnostics](docs/maintenance/m3-backup-recovery.md).

## Project status and validation

The milestones document is the source of truth for acceptance state and remaining gates: [project milestones](docs/milestones.md).

The original hardware baseline is recorded in [Physical Workstation Acceptance — 2026-11-30](docs/qa/physical-workstation-acceptance-2026-11-30.md). The historical 2026-11-30 clean-install record covers 40 base packages and 15 application records at that point in time. The current Alpha.109.3 physical-host check in Physical CI #470 passed the updated 43-package base manifest and all 16 applications (12 official native packages and 4 Flathub applications). This is a read-only package/source result, not a second clean-install rehearsal or proof that every application launches. See the [fresh clean-install acceptance record](docs/qa/clean-install-package-acceptance-2026-11-30.md). Individual application runtime and hardware revalidation remain open. The user has confirmed Wake-on-LAN works.

The restricted self-hosted Arch runner has been re-registered and is online; exact-head Physical CI #470 passed on 2026-12-01. The resume helper now tolerates the UTF-8 BOM and checks the correct `gitHubUrl` field in runner metadata. Physical CI is online again; the first run found two stale/ordering-sensitive Settings tests, now corrected. The safe resume procedure is documented in [Runner Security](docs/runner-security.md) and automated by `scripts/ci/complete-physical-runner-service.sh`. Physical CI validates manifests, unit tests, application preflight, shell syntax, the update journal, Control Center deployment dry-run and installer dry-runs. A green CI result does not prove that a clean install or every application works on fresh hardware.

- [First-session guide](docs/first-session-guide.md)
- [Upstream comparison and design decisions](docs/upstream-comparison.md)
- [Architecture](docs/architecture.md)
- [Quality-assurance strategy](docs/quality-assurance.md)
- [Runner security boundary](docs/runner-security.md)
- [Physical hardware baseline](docs/hardware-baseline.md)
- [Clean reinstall rehearsal](docs/qa/clean-reinstall-rehearsal.md)
- [M5/M6 interactive desktop acceptance](docs/qa/m5-m6-desktop-acceptance.md)
- [M5 visual customization and unified application appearance](docs/m5-visual-customization.md)
- [Fresh clean-install package acceptance](docs/qa/clean-install-package-acceptance-2026-11-30.md)
- [Installation strategy](docs/installation-strategy.md)

**Latest Beta validation (2026-12-01):** Physical CI #544 passed on the consolidated Beta head with **399 automated tests**, manifest and safety validation, shell syntax, installer/deployment dry-runs, and read-only physical-host checks. The host checks confirmed **43/43 base packages** and **16/16 applications** from approved sources (12 official native and 4 Flathub). This does not replace application runtime or hardware acceptance.

## Contributing

Keep changes small, tested, documented and non-destructive by default. Do not bypass the fixed manifest, repository provenance checks, read-only UI boundary or protected-storage policy. See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).
