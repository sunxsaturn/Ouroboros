# Ouroboros

An independent, reliability-first Arch Linux + Hyprland desktop environment. **GitHub is the source of truth.**

> **Current version:** `0.1.0-alpha.110.5`. The project continues to prioritize reproducible installation, transactional user configuration and physical-workstation evidence. M5 is one central Settings app for appearance, Waybar, Hyprland, audio, notifications and updates; Alpha.106 adds a searchable, read-only reference for all 32 shipped Hyprland shortcuts; Alpha.106.1 fixes GTK application startup. Alpha.107 expands Waybar to 16 selectable modules and replaces the two-step audio picker with a single Waybar-anchored input/output dropdown. Alpha.107.1 preserves existing spacing defaults and wallpaper accent CSS compatibility while hardening popup path validation. Alpha.107.2 fixes the popup path helper's missing `os` import. Alpha.107.3 introduced persistent audio-device aliases. Alpha.108.0 moves name editing and reset controls into Settings → Audio, leaving the Waybar popup as a concise output/microphone switcher; it also refreshes the bar with coordinated capsule-based monochrome light/dark surfaces and shorter icon-led module labels. Alpha.108.1 removes predefined Waybar accent hues: the active wallpaper now supplies all chromatic highlights, with an image-luminance grayscale fallback only when no eligible hue exists. Alpha.108.2 aligns the shared appearance and read-only live-session acceptance checks with that neutral fallback. Alpha.109 adds Hyprshot as the required official Arch Extra screenshot utility, with Print Screen shortcuts for active-monitor, active-window and region capture. Alpha.109.1 hardens Settings startup diagnostics and makes every Settings preview accent follow the active wallpaper, with grayscale-only fallback when no eligible wallpaper palette exists. Alpha.109.2 neutralizes the shipped Qt and Fuzzel starter palettes, so chromatic accents appear only after runtime wallpaper tokens are applied. Alpha.109.3 renames the three desktop applications to **Settings**, **Wallpapers** and **Control Center**, removing project branding from their menu entries and window headers while preserving internal application IDs. Alpha.109.4 aligns the clean-install command, current application counts and acceptance documentation with the tested M5/M6 integration branch. Alpha.109.5 adds four neutral Waybar surface styles—Capsule, Minimal, Flat and Translucent—with live preview, transactional apply/restore and schema-7 migration; wallpaper-derived accent tokens remain authoritative. Alpha.109.6 fixes the missing Waybar module-padding and corner-radius controls that prevented Settings from completing startup. Alpha.109.7 refines the Settings window with larger page typography and content cards, a wider navigation rail and scrollbar, a larger initial window, and no M5 footer branding. Alpha.109.8 adds a Settings-only deployment mode that leaves Waybar configuration, the Wallpaper launcher and rotation services untouched. Alpha.109.9 fixes backup tracking when Settings-only deployment replaces an existing Settings launcher and adds regression coverage for that exact case. Alpha.109.10 separates the Audio friendly-name label, text field and action buttons into a stacked layout to prevent narrow-window overlap. Alpha.110.0 publishes wallpaper-derived RGB through the standard XDG Desktop Portal accent-color setting for compatible apps, adds a direct Kitty accent include, extends Qt 6 palettes to the Accent role, and adds live checks for portal and terminal integration. Alpha.110.1 reloads the session D-Bus activation catalog before restarting the portal frontend. Alpha.110.2 runs the wallpaper accent backend as a supervised, enabled systemd user service, exports its Settings interface before acquiring the readiness bus name, and verifies that the service starts before restarting the portal frontend. Alpha.110.3 corrects the PyGObject D-Bus object-registration signature and callback arities, with regression tests for the live backend API. Alpha.110.4 makes Waybar live acceptance compare the exact managed wallpaper-derived CSS block, including its contrast-adjusted tokens, instead of requiring the raw source hex. Some applications with their own theme engines may still ignore system accents. No approved screenshot hue is retained as a preset. M6 now includes the Wallpapers app with folder previews, automatic rotation and wallpaper-driven accents; the user confirmed the deployed app is working on the physical workstation on 2026-12-01. Owner-operated live Wallpaper readiness and second-wallpaper transition checks passed on 2026-12-01: the owner confirmed that Next changed the wallpaper-derived accent visibly across Waybar, GTK, Fuzzel, SwayNC, Hyprland and Kitty while preserving the selected Light/Dark mode. The live check reported: 26 images, current-image decoding, saved-palette consistency, allowed accent hues, and Waybar, GTK 3/4, Fuzzel, SwayNC, Hyprland, Kitty, Qt 5/6 and XDG Desktop Portal all reported ready. These checks establish configuration/interface readiness, and the owner subsequently confirmed visible second-wallpaper accent propagation across Waybar, GTK, Fuzzel, SwayNC, Hyprland and Kitty, while preserving Light/Dark mode. The owner also confirmed automatic wallpaper rotation and synchronized wallpaper-derived accents. The exact configured interval and number of observed cycles were not recorded. Remaining M1/M2 hardware/runtime gates are tracked separately. M4's read-only Control Center remains visually accepted. Alpha.110.5 gives the project the user-facing name **Ouroboros** and adds an offline first-session guide to Control Center. Existing application IDs, service names, repository identifiers and user-data paths retain their historical names for compatibility; no filesystem migration is performed by this rebrand. This is an alpha, not a production release.

## Installation

On a clean Arch installation, use the current tested alpha integration branch and run this as one command:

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

The project has one comprehensive **Settings** application for global appearance, Waybar themes/layouts/icons/fonts, Hyprland configuration, audio, notification styling and updates. Customization is a section inside Settings, not a separate application. The GTK4 Settings app has six navigation sections. Appearance, audio device selection, the Waybar Studio core and Hyprland Studio core (layout, gaps, borders, rounding and opacity) are implemented with bounded controls and safe apply/rollback. The read-only shortcut reference does not edit bindings. Waybar Studio now manages 16 elements—launcher, workspaces, window title, MPRIS media, CPU, memory, temperature, root-disk usage, network throughput, Bluetooth, audio, notifications/DND, keyboard layout, idle inhibitor and tray—with visibility, zone placement, order presets and custom order. Its previewable Capsule, Minimal, Flat and Translucent surface styles change only neutral geometry and opacity, never accent hue. Clicking the Waybar audio indicator opens one compact popup anchored to the bar edge. Playback outputs and microphones appear in the same compact list, with current defaults marked. Each device can be selected in Settings and given a persistent friendly name or restored to its hardware name. The Waybar popup contains only concise output/microphone selection rows. Friendly names appear discreetly in the bar tooltip and selector; renaming never changes PipeWire/WirePlumber node properties. It does not open a separate audio-control window, restart audio services or move active application streams. Advanced Hyprland monitor/input/keybinding editors and the graphical Updates center remain in development. Notifications has bounded SwayNC styling controls, preview, apply and restore defaults. Updates checks project releases, Arch packages and Flathub apps separately without applying changes.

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

## Contributing

Keep changes small, tested, documented and non-destructive by default. Do not bypass the fixed manifest, repository provenance checks, read-only UI boundary or protected-storage policy. See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).
