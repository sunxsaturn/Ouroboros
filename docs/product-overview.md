# Ouroboros product overview

Ouroboros is a single, integrated Arch Linux + Hyprland workstation distribution/configuration project. Its supported path is one complete installer, one fixed workstation application set and one coordinated desktop experience. It is not a general-purpose installer for other distributions or desktop environments.

## Installation and first boot

The supported entry point is the root `install.sh` script:

```bash
curl -fsSL https://raw.githubusercontent.com/sunxsaturn/ouroboros/main/install.sh | bash
```

It performs a complete preflight before changing the system, then deploys the base workstation and every supported Ouroboros component in one flow. It does not ask users to install Settings, Waybar, Wallpapers, Image Viewer, Control Center or the login greeter separately. Run it as the normal desktop user, never as root.

The installation includes:

- Base packages and required system utilities.
- All 15 manifest-defined applications.
- NetworkManager, Bluetooth, polkit, PipeWire/WirePlumber dependencies and SDDM integration.
- The managed Hyprland Lua profile, default keybindings, shell configuration and user-session startup.
- Waybar, Fuzzel, Kitty, Zsh, Power Menu and application autostart.
- Settings, Wallpapers, the built-in Image Viewer, Control Center and Ouroboros Glass SDDM theme.
- The original Ouroboros Arcana heraldic icon theme and dragon-talon cursor theme, integrated across GTK, Qt, Hyprland and supported Flatpak apps.
- Wallpaper rotation and wallpaper-derived accent synchronization, including automatic recoloring of Arcana application-glyph accents.
- Supported data-volume discovery and UUID-based persistent mounts.

## Shipped application set

Every normal installation selects all 15 records in `manifests/applications.toml`. The source policy is official Arch repositories first, Flathub only for declared fallbacks, and no AUR.

| Application | Delivery |
|---|---|
| Hyprshot | Official Arch |
| Firefox | Official Arch |
| EasyEffects | Official Arch |
| qpwgraph | Official Arch |
| Guitarix | Official Arch |
| Calf plugins | Official Arch |
| Steam | Official Arch |
| Steam 32-bit Mesa (`lib32-mesa`) | Official Arch |
| Steam 32-bit Vulkan/RADV (`lib32-vulkan-radeon`) | Official Arch |
| Prism Launcher | Official Arch |
| Heroic Games Launcher | Flathub |
| Discord | Flathub |
| Spotify launcher | Official Arch |
| Whatsie | Flathub |
| REAPER | Official Arch |

The Steam 32-bit runtime records are separate dependencies; the manifest contains 15 application records in total. See [Complete Workstation Applications](applications.md) for exact package/app IDs and provenance checks.

## Desktop and session

| Area | Included behavior |
|---|---|
| Compositor | Hyprland with one managed Lua configuration, 125% desktop scaling and validated deployment |
| Display compatibility | Highest advertised physical mode/refresh; XWayland 1:1 output and SDL physical-mode hints for compatible games |
| Login | SDDM with Ouroboros Glass; selected on first install |
| Visual identity | Gothic Ouroboros Arcana application glyphs with wallpaper-reactive accents, fixed black/silver detailing and a dragon-talon cursor |
| Panel | Waybar with seven presentation styles, wallpaper-aware styling and tooltips |
| Launcher | Fuzzel |
| Terminal | Kitty |
| Shell | Zsh with a managed Git-aware prompt and Fastfetch |
| Power | Native GTK4 Power Menu with confirmation for session-ending actions |
| Screenshots | Hyprshot monitor, window and region capture shortcuts |
| Autostart | Declared desktop apps start in their assigned workspaces without stealing initial focus |
| User services | Supervised Waybar, wallpaper daemon and wallpaper timer/restore services |

The normal installer enables SDDM and selects `graphical.target`. It does not restart the active SDDM process during installation and does not change authentication, session or autologin policy.

## Settings application

The single Settings application contains:

1. **Appearance** — System, Light and Dark appearance preference.
2. **Network** — NetworkManager device, Wi-Fi, profile and supported connection properties; advanced properties open the native editor.
3. **Waybar** — module presentation and seven styles: Capsule, Minimal, Flat, Translucent, Islands, Outline and Compact.
4. **Hyprland** — supported layout, gaps, borders, rounding, opacity and motion controls.
5. **Keybindings** — editable shortcuts with duplicate/key validation, backups, compositor reload and rollback on failure.
6. **Audio** — PipeWire/WirePlumber device/profile selection and endpoint controls.
7. **Notifications** — supported SwayNC presentation.
8. **Login Screen** — SDDM theme and wallpaper snapshot for a boot-safe greeter background.
9. **Updates** — read-only checks for Ouroboros, Arch and Flathub; no upgrades are applied.

Supported changes apply immediately. Each backend has its own documented validation and rollback boundary; not every external application's settings are managed by Ouroboros.

## Wallpapers and dynamic accents

The Wallpapers application supports:

- Selecting a local image folder and browsing paginated previews.
- Applying the first image immediately.
- Random or sequential rotation.
- Configurable interval, pause/resume, next and previous.
- A user-level systemd timer and awww wallpaper backend.
- Palette extraction on each wallpaper change.
- Synchronizing supported GTK3/GTK4, Qt 5/6, Waybar, Fuzzel, SwayNC and Hyprland surfaces.
- Recoloring saturated Arcana application-glyph accents from the same wallpaper palette while preserving black backgrounds and silver filigree; neutral wallpapers use silver-toned accents.
- Preserving the global System/Light/Dark selection while changing wallpaper-derived accents.
- Last-known-good restoration when publication of a new image or palette fails.

A normal fresh first session recognizes the supported local wallpaper folder locations when present and starts the configured 15-minute random rotation. Saved preferences and deliberate folder selections take priority. The system scans the selected local folder; it does not download, scrape or discover wallpapers online.

## Image Viewer

Ouroboros includes a native GTK4 Image Viewer, deployed with the project applications rather than recorded as an extra manifest package. It opens local files from the application launcher or file manager. Opening a single image automatically discovers the supported image files in that same folder, keeps the opened image selected and enables Previous/Next navigation in natural filename order. Non-image files and subfolders are skipped; folder paths can also be opened directly. The viewer reports each image's original width and height in pixels, and repeated launches reuse its existing application window.

## Control Center

Control Center is a native GTK4, unprivileged and read-only application with six pages:

- Overview
- Quick Start
- Desktop
- Hardware
- System Manager
- Recovery

It summarizes health and provides first-session guidance. It does not install packages, mutate services, mount or format disks, or apply system changes.

## Storage, backup and safety

- The installer discovers eligible attached data filesystems and configures UUID-based persistent mounts below `/mnt`.
- Root, boot, EFI, swap, unformatted, locked-encrypted and unsupported filesystems are excluded.
- It never partitions, formats, repairs, resizes or erases a disk.
- New data-volume fstab entries are `nofail` with fsck pass `0`.
- Backup/recovery snapshots the project-managed Hyprland Lua configuration with checksums and a guarded restore workflow.
- Recovery does not restore packages, Flatpak apps, services, bootloader state, mounts, application data or the complete operating system.
- Diagnostics are allowlisted, bounded and best-effort redacted; they are not uploaded automatically.

## Validation evidence

The release process combines:

- Portable Arch CI for repository, manifest, syntax and automated test validation.
- Physical Arch Desktop CI on the trusted owner workstation for live Hyprland, monitor, Waybar, audio, application-source and wallpaper readiness.
- Manual fresh-install confirmation on the physical target.

Both CI workflows must pass for the exact same `main` commit before the release automation creates a version tag.

## Known limitations and unsupported promises

- The supported product target is Arch Linux x86_64 with Hyprland/Wayland. Other distributions and desktop environments are not supported release targets.
- The 2560×1440 at 155 Hz monitor result is specific to the validated physical display; other monitors must expose their own valid modes and be checked.
- Advanced Hyprland monitor/input editors are not part of the accepted feature set.
- Wallpaper-derived accents only affect applications/surfaces that honor the supported theme or portal mechanisms.
- Online wallpaper discovery/acquisition is not included.
- The update panel is informational and read-only.
- The backup system is not whole-system recovery.
- Physical CI is a snapshot of compatibility on the runner at test time. It cannot guarantee future upstream changes or every peripheral/GPU combination.

## Detailed documentation

See the [documentation index](README.md), [installation guide](installation.md), [first-session guide](first-session-guide.md), [hardware baseline](hardware-baseline.md), [storage safety](storage-safety.md), [quality assurance strategy](quality-assurance.md) and [maintenance policy](maintenance-mode.md).
