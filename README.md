# Arch Hyprland Desktop

A reliability-first, reproducible Arch Linux + Hyprland desktop. **GitHub is the source of truth.**

> **Status:** `0.1.0-alpha.10` — M0 foundation and M1 application-profile integration passed static and physical-runner CI. M2 read-only hardware diagnostics and acceptance procedure are in place; physical acceptance remains pending. This alpha is not a production release; clean-install validation remains outstanding.

## Quick installation

On a clean Arch installation, the default desktop profile includes Firefox Nightly from the AUR. Install and configure `paru` first, then paste this as one command:

```bash
sudo pacman -S --needed git python && git clone --depth=1 https://github.com/sunxsaturn/arch-hyprland-desktop.git "$HOME/arch-hyprland-desktop" && cd "$HOME/arch-hyprland-desktop" && bash install.sh --apply --allow-aur
```

The default `desktop` profile includes communication and audio applications. Firefox Nightly is the browser; the stable `firefox` package is not selected. The Nightly package is an AUR package, so the default profile requires explicit `--allow-aur` and an already-installed `paru` helper. The installer will not bootstrap an AUR helper.

Select another profile with `--profile NAME`; available profiles are `desktop`, `communication`, `audio`, `gaming`, `external` and `full`. Profiles containing AUR packages require `--allow-aur` plus an existing `paru`.

For a plan without changes:

```bash
bash install.sh --dry-run --allow-aur
bash install.sh --dry-run --profile gaming
bash install.sh --dry-run --profile external --allow-aur
```

## Application profiles

Profiles are declared in `manifests/applications.toml`. The installer resolves included profiles, deduplicates packages, checks installed state, package availability and dependency resolution before any system changes.

| Profile | Applications | Source |
|---|---|---|
| `desktop` | Firefox Nightly, EasyEffects, qpwgraph, Guitarix, Calf | Mixed; AUR opt-in required |
| `communication` | Firefox Nightly | AUR; opt-in only |
| `audio` | EasyEffects, qpwgraph, Guitarix, Calf | Official Arch repositories |
| `gaming` | Steam, RPCS3, Prism Launcher | Official Arch repositories |
| `external` | Discord, Spotify, Whatsie, REAPER, Heroic Games Launcher | AUR; opt-in only |
| `full` | All profiles | Mixed; AUR opt-in required |

AUR packages execute third-party build scripts. They are excluded unless `--allow-aur` is supplied, and require `paru` to be installed already. The installer runs `paru` as the normal user, never as root, and does not automatically install helpers or add third-party repositories. Review PKGBUILDs and their dependencies before approving an AUR transaction.

The preflight checks the configured package metadata and installed package database. If metadata is stale or a package is unavailable, it stops before changing the system. Official package dependencies are resolved by pacman during the explicitly approved transaction; AUR dependencies are handled by paru.

## Safety guarantees

- The unified installer defaults to dry-run; application installation requires explicit `--apply` and interactive confirmation.
- All selected package sources and package availability are checked before the first system change.
- AUR packages are opt-in and never run through sudo.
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
- **M2 — Physical hardware integration:** diagnostics and acceptance procedure added; physical evidence pending.
- **M3 — Recovery and diagnostics.**
- **M4 — Control Center and System Manager.**
- **M5 — Visual refinement.**
- **M6 — Wallpaper system.**
