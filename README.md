# Ouroboros

An independent, reliability-first Arch Linux + Hyprland desktop environment. **GitHub is the source of truth.**

**Status: Owner-authorized visual synchronization and reliability maintenance — current product version: `1.4.1`.**
**Current version: `1.4.1`.**
**Release policy:** the owner authorized a 125% desktop scaling default with XWayland 1:1 output and retained native SDL display modes. Unrelated feature development remains frozen; the project returns to maintenance mode after this release. See [Maintenance Mode](docs/maintenance-mode.md).

Ouroboros provides one fixed Arch workstation installation, Hyprland desktop configuration, Settings, Wallpapers, Image Viewer and a read-only Control Center. Its first-party Ouroboros Obsidian theme styles GTK 3/4 windows, headers, controls, menus, lists, popovers and scrollbars instead of leaving GTK on Adwaita. Neutral obsidian/silver surfaces remain stable while the active wallpaper drives validated accent roles across supported GTK/Qt, Waybar, Fuzzel, SwayNC, Hyprland, Kitty, icon, cursor and portal integrations. Waybar uses dedicated Ouroboros Arcana SVG artwork for every module glyph and workspace state across all seven surface styles; tray applications resolve their own themed icons through the Arcana GTK icon theme. The GTK theme is installed in both the XDG theme directory and the legacy .themes location; Flatpak receives read-only access to that one theme. The installer prioritizes official Arch packages and uses Flathub only for declared fallbacks; AUR is not used.

**1.0 acceptance:** M1–M6 owner-operated acceptance is recorded in the milestone and QA documentation. Recovery is accepted only within its documented configuration backup/restore scope; whole-system, package, service, mount or boot rollback is not claimed. See the [Ouroboros 1.0.0 release record](docs/releases/1.0.0.md) and [milestones](docs/milestones.md).

**Ouroboros naming:** the product and GitHub repository are both named Ouroboros. Some installed app IDs, systemd unit names and user-data paths retain historical `arch-hyprland-desktop` identifiers for compatibility; changing those requires a tested migration rather than a global text replacement.

Start with the [documentation index](docs/README.md) for the complete product guide, installation, feature inventory, hardware/storage boundaries, QA evidence, maintenance policy and release history.
## Ouroboros Arcana visual identity

Ouroboros Arcana is a medieval heraldic icon family for the desktop: custom application glyphs plus Freedesktop MIME/file, folder/place, device, status, action, category and emblem icons. Each distinct glyph sits on an obsidian heater shield with engraved silver edging, crimson heraldic detail and crossed broadswords as the dominant family motif. The deployer also scans installed desktop entries and generates matching medieval Arcana fallback sigils for application icon names not in the curated set. Immutable SVG templates let the active wallpaper recolor the complete icon family and master crest without losing the original artwork.

The Ouroboros Cursor theme uses a coordinated medieval arcane vocabulary. Settings lets you choose the primary pointer silhouette: dragon talon, royal broadsword, crowned scepter, scribe's quill or arcane grimoire. For every selected style, the idle pointer and clickable/hand roles use byte-for-byte identical artwork; text, wait, movement, grab and resize roles retain their dedicated symbols. The selected pointer style is saved in the user's Ouroboros preferences and survives wallpaper changes, theme redeployments and fresh sessions. Both Hyprcursor and legacy XCursor assets are rebuilt from immutable SVG templates at 30px and 60px, with the active wallpaper recoloring every crimson inlay. Each wallpaper palette publication explicitly refreshes the live Hyprland cursor manager through a verified user-owned compositor socket, including from the systemd rotation service.

## Reliability and maintenance

Ouroboros Glass is prepared from durable local snapshots: every wallpaper change updates its normalized PNG background, heraldic crest, validated accent and 30px cursor payload. The login screen therefore remains consistent without mounting the wallpaper SSD at boot. The Waybar, wallpaper-daemon and wallpaper-timer user services use systemd sandboxing with bounded task counts and no-new-privileges; HOME and the wallpaper library remain available to their intended user processes.

The repository audit verifies those service boundaries, deployment manifests, commit-pinned GitHub Actions, least-privilege workflow permissions and the rule that untrusted pull requests never execute on the persistent desktop runner.

## Installation

On a clean Arch installation, run this one command from an interactive terminal as your normal desktop user:

```bash
curl -fsSL https://raw.githubusercontent.com/sunxsaturn/ouroboros/main/install.sh | bash
```

`install.sh` is the complete installation entry point. It preflights every package and deployment bundle before any system change, then installs the base system packages and all 15 manifest-defined applications, configures services and Wake-on-LAN, selects `graphical.target` as the default boot target, deploys the Hyprland Lua desktop profile and default keybindings, installs Settings (including editable keybindings, Waybar/Hyprland Studio, audio, network, notifications, Login Screen and Updates), the GTK 3/4 Ouroboros Obsidian widget theme, Power Menu, Wallpapers, the Image Viewer, wallpaper services and the read-only Control Center, the SDDM helper and Ouroboros Glass greeter. On first install it selects Ouroboros Glass; a pre-existing `/etc/sddm.conf.d/90-ouroboros.conf` is preserved so saved Login Screen preferences survive reinstalls. The greeter reads a boot-safe wallpaper image and a separately validated wallpaper-accent snapshot from `/var/lib/sddm/ouroboros`; accent tokens recolor the focus, selection and sign-in controls while missing or invalid snapshots fall back to crimson. SDDM is not restarted during installation, and authentication/autologin policy is not changed. No separate feature installer or post-install deployment command is required. The installer bootstraps Git/Python if needed, downloads the complete repository into a temporary directory, runs the full preflight, and automatically applies the installation without a yes/no confirmation. Sudo may still request the account password for privileged operations. The temporary checkout is removed when the installer exits. To preview only, run `curl -fsSL https://raw.githubusercontent.com/sunxsaturn/ouroboros/main/install.sh | bash -s -- --dry-run`.

For live hardware validation, Ouroboros can use the owner's Arch desktop as a **trusted self-hosted runner**. Physical CI is restricted to trusted `main` pushes and manual runs; pull requests always use disposable GitHub-hosted CI. The runner operates as the normal desktop user only inside the Hyprland graphical session. See the [physical runner security and setup guide](docs/qa/physical-runner.md).

On first Hyprland login, one ordered session initializer applies the saved Obsidian appearance before starting Waybar through a supervised systemd user service with explicit config and stylesheet paths, restores or discovers the wallpaper library after the SSD mount is ready, and starts the desktop applications. It records diagnostics at `~/.local/state/ouroboros/session-startup.log` and preserves saved wallpaper preferences when a volume is late or unavailable. Waybar/Fuzzel glass surfaces use 60% opacity; Hyprland windows start with 95% active and 90% inactive opacity unless changed in Settings. Zsh includes a built-in two-line Git-aware prompt theme and Fastfetch, without external frameworks. It also auto-selects `Wallpapers Sun` from the SSD at `/mnt/SSD SATA/Wallpapers Sun` or `/mnt/SSD-SATA/Wallpapers Sun`, when present, then starts random 15-minute rotation while preserving the saved desktop appearance palette. Existing wallpaper preferences are preserved. When neither known path is available, open **Wallpapers** and select a local image folder. All eligible supported data filesystems attached during installation are discovered automatically and mounted persistently below `/mnt`. The optional read-only `python scripts/ci/host_m1_complete_acceptance.py` command is for package/source acceptance evidence, not an installation step. See [M1/M1.1 acceptance](docs/qa/m1-complete-install-acceptance.md) and the [clean-reinstall rehearsal](docs/qa/clean-reinstall-rehearsal.md). The installer does not partition, format or repair disks. All supported data filesystems are discovered by UUID and mounted persistently below `/mnt`, including every Kingston SA400 model and filesystem supported by the installer. A volume labelled `SSD SATA` maps to `/mnt/SSD SATA`. The installer does not partition, format, run filesystem repair, or schedule automatic fsck. New data-volume fstab entries use fsck pass `0`, so no automatic filesystem checks or repairs are scheduled.

## Application delivery policy

**Official Arch packages first; Flathub only as a declared fallback; AUR is forbidden.**

All 15 applications in `manifests/applications.toml` are selected on every normal installation. Native packages are pinned to the official `core`, `extra` and `multilib` repositories. Twelve applications use official native packages, including Hyprshot; the three applications without a suitable declared native package use fixed Flathub references. The installer validates repository provenance, Flatpak origin and remotes before package changes. It does not widen sandbox permissions automatically.

See [the complete workstation application set](docs/applications.md).

See [Stable accent coverage and application compatibility](docs/appearance-accent-coverage.md) for the shared portal integration, directly managed applications and known limitations.

## Image Viewer

The bundled GTK4 Image Viewer opens local images from the application menu or file manager. When you open one image, it automatically finds the supported image files beside it and enables Previous/Next navigation through that folder in natural filename order (so 2 comes before 10). The opened image stays selected; non-image files and subfolders are skipped. It also accepts a folder path directly and displays each image's original pixel dimensions (width × height). The **Move to Trash** action asks for confirmation and moves the current image to the desktop Trash, where it can be restored; it never permanently deletes an image. It is deployed with the same Settings bundle and does not add a package-manifest record.

## Control Center

Control Center is a native GTK4, read-only application with six pages: Overview, Quick Start, Desktop, Hardware, System Manager and Recovery. Quick Start provides an offline first-session walkthrough for Settings, Wallpapers, the keyboard and mouse shortcuts, Hyprshot, read-only status checks and verified configuration snapshots. It launches from the desktop application menu after user-local deployment.

- The layout adapts between one and two status-card columns.
- `Ctrl+1` through `Ctrl+6` navigate the pages; `Ctrl+R` refreshes status.
- Keyboard focus has a visible border.
- Light/dark appearance follows the desktop's GTK system color-scheme preference and updates while the app is open (GTK 4.20+).
- Text uses relative sizing. Optional isolated preview modes are available for light and high-contrast visual review.
- The application is unprivileged and read-only. It provides no package, service, mount, disk, boot or configuration mutation.

The user has accepted the light palette and both dark/high-contrast and light/high-contrast previews on the physical Arch workstation. Screen-reader functionality is not a project requirement.

See [Control Center design, behavior and safety boundaries](docs/m4-control-center.md).

## Settings and Wallpapers

The project has one **Settings** application with KDE-inspired, native Hyprland categories: **Appearance, Network, Waybar, Hyprland, Keybindings, Audio, Notifications, Login Screen and Updates**. Supported controls apply immediately; there are no Apply buttons. Writes are validated, backed up and rolled back where the backend supports it.

- **Network** manages saved NetworkManager profiles, Wi-Fi state and access points. The page exposes profile/network name, IPv6 mode, Ethernet speed negotiation, speed and duplex. **All NetworkManager options** opens the native profile editor for advanced properties. Settings never reads or stores connection secrets.
- **Keybindings** is now editable. Change a shortcut string, press Enter, and Ouroboros validates duplicates and key names, saves a backup, reloads Hyprland and rolls back if reload fails.
- **Waybar** has seven previewable surface treatments: Capsule, Minimal, Flat, Translucent, Islands, Outline and Compact. The clock is the only text module and uses a large 24 px date/time display; every other shipped module stays icon-only, with details in tooltips. The Updates glyph opens Settings directly on the Updates page. The update check remains read-only.
- **Audio** uses PipeWire/WirePlumber and QPWGraph-matched device names. The Waybar audio popup contains separate default playback-output and microphone selectors, each paired with a continuous 0–100% slider and mute switch. Repeated clicks reuse the same popup; scrolling adjusts default playback in five-percent steps. Audio services are not restarted and active streams are not moved.
- **Login Screen** includes Ouroboros Glass, a custom SDDM theme with translucent credential fields, selected automatically on a clean first install. Reinstalls preserve an existing managed Login Screen selection. Settings can copy the current wallpaper into a root-owned system snapshot so the greeter can load it at boot even when the original wallpaper volume is not mounted. Theme changes take effect at the next greeter start; authentication and session policy are not modified.

Existing Waybar module placement, ordering, custom modules and non-presentation options are preserved during the appearance migration. The Obsidian GTK widget framework and Waybar's neutral surfaces remain stable while eligible wallpaper hues drive accent roles across supported consumers. Advanced Hyprland monitor/input editors remain in development. Zsh is deployed as the account default login shell together with a backed-up, offline `~/.zshrc` configuration.

The **Wallpapers** application provides a local folder picker, paginated image previews, immediate first-image application, configurable rotation interval/order, pause/resume, next/previous controls and a user-level systemd timer with awww. On a clean first login, it recognizes the known SSD library path and starts a random 15-minute rotation automatically; saved preferences and deliberate user selections take priority. After a wallpaper is committed, Ouroboros derives its accent and independently updates the Obsidian GTK3/4 and Qt5/6 accent roles, Waybar, Fuzzel, SwayNC, Hyprland borders, Kitty, the XDG Settings portal accent-color, Arcana application/file/device icons, the master crest, and Hyprcursor/XCursor. The Obsidian widget surfaces do not rotate with the wallpaper; only supported accent, selection and focus roles change. A failed consumer never rolls back the wallpaper or blocks the others; the timer retries incomplete accent updates without advancing the wallpaper schedule. Updates use bounded commands, managed CSS blocks, immutable vector templates and targeted reloads, never a full compositor restart. GTK/Qt apps that cache appearance may need restarting; applications with their own independent theme settings or no system-accent support cannot be forced to follow the desktop. The application follows the global Light/Dark appearance. It scans only the selected folder; there is no online search, discovery or automatic acquisition.

The managed Hyprland Lua configuration applies the highest advertised refresh mode at compositor startup (highrr) and defaults the desktop to 125% fractional scaling. On the validated AOC Q27G2SG4, the physical output remains 2560×1440 at 155 Hz while the logical desktop is 2048×1152. Saved Hyprland Studio monitor profiles take precedence. XWayland clients are kept at 1:1 compositor scale to avoid fractional upscaling; older XWayland desktop applications may consequently look smaller. SDL Wayland mode-emulation and scale-to-display hints remain enabled so compatible games can request physical display modes. This is a compatibility preference, not a guarantee for every non-SDL or Wine/Proton title. A post-start helper verifies the active mode and reports a mismatch without issuing unsupported or temporary runtime monitor commands.

The existing Control Center remains read-only. See [M5 Settings and desktop customization](docs/m5-visual-customization.md) and [M6 Wallpaper system](docs/m6-wallpaper-system.md).

## Screenshots

Hyprshot is included in every complete workstation installation. **Print Screen** captures the active monitor; **Super + Print Screen** captures the active window; **Super + Shift + Print Screen** opens interactive region selection. Screenshots are saved in the Pictures directory and copied to the clipboard. Hyprshot uses Grim as an automatically installed runtime dependency, so Grim remains present underneath the Hyprshot workflow.

## System and storage safety

The installer does not partition, format, repair or resize disks. It discovers eligible supported attached data filesystems and creates UUID-based persistent `/etc/fstab` entries with `nofail`. Root, boot, EFI, swap, unformatted, locked-encrypted and unsupported volumes are skipped. Kingston SA400 devices are not excluded by model. New entries use fsck pass `0`. See [storage discovery and automatic mounting](docs/storage-safety.md).

The Hyprland deployment target is the single Lua configuration, `config/hyprland/hyprland.lua`. The deployer uses a dry-run by default, backs up an existing regular file before replacement, and rejects symlinks.

## Backup, recovery and diagnostics

The M3 tooling creates private, checksummed snapshots of the project-managed Hyprland Lua configuration, supports explicit restore, records interrupted restore intent, and exposes a private project-update journal. Diagnostics are allowlisted, bounded and best-effort redacted; reports are not saved or uploaded automatically.

This is not a whole-system backup or rollback engine. Package transactions, Flatpak changes, services, mounts, boot state and system upgrades are not automatically reversed.

See [M3 backup, recovery and diagnostics](docs/maintenance/m3-backup-recovery.md).

## Project status and validation

Ouroboros **1.4.0** adds persistent 125% desktop scaling while preserving native display-mode selection for compatible games. [1.3.3](docs/releases/1.3.3.md) fixed the Image Viewer Trash confirmation dialog; [1.3.2](docs/releases/1.3.2.md) introduced the recoverable action. [1.3.1](docs/releases/1.3.1.md) added folder-aware Previous/Next navigation, and [1.3.0](docs/releases/1.3.0.md) introduced the viewer and Waybar audio controls. Publication is gated on successful Portable Arch CI and Physical Arch Desktop CI runs for the exact same `main` commit.

See the [documentation index](docs/README.md), [complete feature inventory](docs/product-overview.md), [maintenance policy](docs/maintenance-mode.md) and [release history](CHANGELOG.md).

## Contributing

Keep changes small, tested, documented and non-destructive by default. The owner-authorized 1.4.0 desktop-scaling update is narrowly scoped; unrelated feature work remains frozen and the project returns to maintenance mode after its release. Follow [CONTRIBUTING.md](CONTRIBUTING.md), [maintenance policy](docs/maintenance-mode.md) and [SECURITY.md](SECURITY.md).
