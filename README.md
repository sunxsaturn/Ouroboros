# Arch Hyprland Desktop

A reliability-first, reproducible Arch Linux + Hyprland desktop. **GitHub is the source of truth.**

> **Status:** `0.1.0-alpha.10` — M0 foundation and M1 application-profile integration passed static and physical-runner CI. Flatpak-first application delivery is now a major implementation priority. M2 read-only hardware diagnostics and acceptance procedure are in place; physical acceptance remains pending. This alpha is not a production release; clean-install validation remains outstanding.

## Application delivery policy

The project uses a strict two-tier application strategy:

1. **Official Arch repositories first** — use `pacman` for system components, drivers, audio tools and applications packaged by Arch.
2. **Flathub second** — use Flatpak for desktop applications not supplied by the official Arch repositories.

No third-party package helper or build-recipe workflow is part of the installer. Flatpak itself is installed from Arch's official `extra` repository. The installer adds the official Flathub remote only when a selected profile actually needs Flatpak applications.

Flatpak applications are installed system-wide so the installer can manage them consistently. The project does not silently change application permissions; sandbox permissions and hardware access must be reviewed and tested as part of application acceptance.

## Quick installation

On a clean Arch installation, paste this as one command:

```bash
sudo pacman -S --needed git python && git clone --depth=1 https://github.com/sunxsaturn/arch-hyprland-desktop.git "$HOME/arch-hyprland-desktop" && cd "$HOME/arch-hyprland-desktop" && bash install.sh --apply
```

The default `desktop` profile includes stable Firefox plus the audio applications. Flatpak is installed with the base system, but Flathub is configured only when a profile containing Flatpak applications is selected.

Select another profile with `--profile NAME`; available profiles are `desktop`, `communication`, `audio`, `gaming`, `flatpak` and `full`.

For a plan without changes:

```bash
bash install.sh --dry-run
bash install.sh --dry-run --profile gaming
bash install.sh --dry-run --profile flatpak
bash install.sh --dry-run --profile full
```

## Application profiles

Profiles are declared in `manifests/applications.toml`. The installer resolves included profiles, deduplicates applications, checks installed state and verifies official package metadata before any system changes. On a first-time Flatpak setup, the dry-run explains that Flathub will be configured during the approved apply run; each application ID is then verified against Flathub before installation.

| Profile | Applications | Delivery |
|---|---|---|
| `desktop` | Firefox, EasyEffects, qpwgraph, Guitarix, Calf | Official Arch repositories |
| `communication` | Firefox | Official Arch repositories |
| `audio` | EasyEffects, qpwgraph, Guitarix, Calf | Official Arch repositories |
| `gaming` | Steam, RPCS3, Prism Launcher | Official Arch repositories |
| `flatpak` | Discord, Spotify, Whatsie, REAPER, Heroic Games Launcher | Flathub |
| `full` | All profiles | Official Arch + Flathub |

### Flathub application IDs

| Application | Flathub ID |
|---|---|
| Discord | `com.discordapp.Discord` |
| Spotify | `com.spotify.Client` |
| Whatsie | `com.ktechpit.whatsie` |
| REAPER | `fm.reaper.Reaper` |
| Heroic Games Launcher | `com.heroicgameslauncher.hgl` |

Flathub listings can be community-maintained and are not automatically endorsed by the upstream application developer. Spotify and REAPER listings, for example, are marked unverified by Flathub. Discord's Flatpak sandbox has feature limitations, including game-activity process detection. These trade-offs must remain visible in the app documentation and be included in physical acceptance testing.

## Safety guarantees

- The unified installer defaults to dry-run; application installation requires explicit `--apply` and interactive confirmation.
- Official package availability is checked before the first system change.
- Flathub is added only for a selected Flatpak profile; application IDs are checked before installation.
- Flatpak installs are system-wide and use the explicit Flathub remote; no arbitrary remote or app ID can be injected through user input.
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
scripts/install/     Package, application, user-config, service and storage setup
systemd/             Project system services
tests/               Standard-library automated tests
install.sh           Unified one-command installation entry point
```

## Milestones

- **M0 — Installer foundation:** validated.
- **M1 — Application integration:** validated by static and physical-runner CI.
- **M1.1 — Flatpak-first delivery:** implementation underway; official Arch packages remain first, Flathub is the preferred secondary source.
- **M2 — Physical hardware integration:** diagnostics and acceptance procedure added; physical evidence pending.
- **M3 — Recovery and diagnostics.**
- **M4 — Control Center and System Manager.**
- **M5 — Visual refinement.**
- **M6 — Wallpaper system.**
