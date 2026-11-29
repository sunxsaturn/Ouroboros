# Arch Hyprland Desktop

A reliability-first, reproducible Arch Linux + Hyprland desktop. **GitHub is the source of truth.**

> **Status:** `0.1.0-alpha.13` — M0 foundation and M1 application-profile integration passed static and physical-runner CI. M1.1 is being expanded to a Flatpak-only user application layer. M2 read-only hardware diagnostics and acceptance procedure are in place; physical acceptance remains pending. This alpha is not a production release; clean-install validation remains outstanding.

## Package delivery policy

**Every user-facing application is installed as a Flatpak from Flathub.** This includes stable Firefox, communication tools, audio applications, plugins, game launchers and emulators. Firefox Nightly is not used.

Native Arch packages are reserved for the operating system and components that must integrate directly with the host: the kernel, firmware, GPU/Vulkan drivers, Hyprland, PipeWire/WirePlumber, portals, networking, system services, Flatpak itself and other essential host utilities. These are installed only from the official Arch repositories. No AUR, package helper, build recipe or third-party native application repository is used.

Flathub is the sole application remote. The installer adds it only when a selected profile requires applications. Application IDs and optional branches are fixed in the manifest; arbitrary remotes, IDs, URLs and install scripts are rejected. Flatpak applications are installed system-wide. The project does not silently widen sandbox permissions: hardware, audio, controller and filesystem access must be documented and tested.

## Quick installation

On a clean Arch installation, paste this as one command:

```bash
sudo pacman -S --needed git python && git clone --depth=1 https://github.com/sunxsaturn/arch-hyprland-desktop.git "$HOME/arch-hyprland-desktop" && cd "$HOME/arch-hyprland-desktop" && bash install.sh --apply
```

The default `desktop` profile installs stable Firefox and the audio desktop applications, all through Flathub. Other profiles are `communication`, `audio`, `gaming`, `communication-extras`, `flatpak` and `full`.

Dry-run examples:

```bash
bash install.sh --dry-run
bash install.sh --dry-run --profile gaming
bash install.sh --dry-run --profile flatpak
bash install.sh --dry-run --profile full
```

## Application profiles

All application entries in `manifests/applications.toml` must have `source = "flatpak"` and a validated Flathub application ID. The application installer refuses native application entries. The base manifest remains separate and contains only host-level Arch packages.

| Profile | Applications | Delivery |
|---|---|---|
| `desktop` | Firefox stable, EasyEffects, qpwgraph, Guitarix, Calf plugins | Flathub |
| `communication` | Firefox stable | Flathub |
| `audio` | EasyEffects, qpwgraph, Guitarix, Calf plugins | Flathub |
| `gaming` | Steam, RPCS3, Prism Launcher, Heroic | Flathub |
| `communication-extras` | Discord, Spotify, Whatsie, REAPER | Flathub |
| `flatpak` / `full` | All applications | Flathub |

### Fixed Flathub IDs

| Application | Flathub ID |
|---|---|
| Firefox stable | `org.mozilla.firefox` |
| EasyEffects | `com.github.wwmm.easyeffects` |
| qpwgraph | `org.rncbc.qpwgraph` |
| Guitarix | `org.guitarix.Guitarix` |
| Calf plugins | `org.freedesktop.LinuxAudio.Plugins.Calf` (branch `25.08`) |
| Steam | `com.valvesoftware.Steam` |
| RPCS3 | `net.rpcs3.RPCS3` |
| Prism Launcher | `org.prismlauncher.PrismLauncher` |
| Discord | `com.discordapp.Discord` |
| Spotify | `com.spotify.Client` |
| Whatsie | `com.ktechpit.whatsie` |
| REAPER | `fm.reaper.Reaper` |
| Heroic Games Launcher | `com.heroicgameslauncher.hgl` |

Some Flathub packages are community-maintained or unverified by the upstream developer. Discord's sandbox cannot scan running processes for game activity. Heroic's Flatpak has documented Wine/Proton and runtime constraints. Steam's Flathub package is community-maintained and not supported by Valve. These are explicit acceptance risks, not reasons to silently fall back to native packages.

## Safety guarantees

- The unified installer defaults to dry-run; application installation requires explicit `--apply` and interactive confirmation.
- Host packages are installed from official Arch repositories only.
- Flathub is the only application remote; every app ID and branch is checked before installation.
- Flatpak installs are system-wide; no arbitrary remote or app ID can be injected through user input.
- Existing Hyprland configuration is backed up before replacement; symlink destinations and protected paths are rejected.
- Data-disk mounting is restricted to explicit UUID-to-target mappings in `manifests/storage-mounts.tsv`; unknown devices are never auto-mounted.
- `/mnt/storage` is an absolute protected boundary: project scripts never access, mount over, unmount, or modify it.
- No project script partitions or formats disks.
- The installer does not reboot or log out automatically.

## Continuous integration

Static validation and Physical CI run on trusted pushes to `main` using the configured self-hosted physical runner. They validate manifests, run automated tests, check shell syntax and exercise non-privileged dry-runs. They do not run `install.sh --apply`.

## Repository layout

```text
.github/workflows/   Main-branch-only CI
config/              Desktop defaults and Hyprland configuration
docs/                Architecture, safety, installation and QA
manifests/           Base, application-profile and storage allowlists
scripts/ci/          Static validation
scripts/host/        Read-only workstation inventory
scripts/install/     Base packages, Flatpak apps, user config, services and storage
systemd/             Project system services
tests/               Standard-library automated tests
install.sh           Unified one-command installation entry point
```

## Milestones

- **M0 — Installer foundation:** validated.
- **M1 — Application integration:** initial profile integration validated.
- **M1.1 — Flatpak-only application layer:** major priority; implementation and physical compatibility validation in progress.
- **M2 — Physical hardware integration:** diagnostics and acceptance procedure added; physical evidence pending.
- **M3 — Recovery and diagnostics.**
- **M4 — Control Center and System Manager.**
- **M5 — Visual refinement.**
- **M6 — Wallpaper system.**
