# Arch Hyprland Desktop

A reliability-first, reproducible Arch Linux + Hyprland desktop. **GitHub is the source of truth.**

> **Status:** `0.1.0-alpha.9` — M0 foundation and M1 application-profile integration passed static and physical-runner CI. Application availability and dependency preflight passed on the physical runner. No applications were installed on the working desktop. This alpha is not a production release; clean-install validation remains outstanding.

## Quick installation

On a clean Arch installation, paste this as one command:

```bash
sudo pacman -S --needed git python && git clone --depth=1 https://github.com/sunxsaturn/arch-hyprland-desktop.git "$HOME/arch-hyprland-desktop" && cd "$HOME/arch-hyprland-desktop" && bash install.sh --apply
```

The default `desktop` profile includes communication and audio applications. Select another profile with `--profile NAME`; available profiles are `desktop`, `communication`, `audio`, `gaming`, `external` and `full`. The `full` profile includes all profiles, including AUR packages, and therefore requires explicit `--allow-aur` plus an already-installed `paru` helper. The installer never bootstraps an AUR helper.

For a plan without changes:

```bash
bash install.sh --dry-run
bash install.sh --dry-run --profile gaming
bash install.sh --dry-run --profile external --allow-aur
```

## Application profiles

Profiles are declared in `manifests/applications.toml`. The installer resolves included profiles, deduplicates packages, checks installed state, package availability and dependency resolution before any system changes.

| Profile | Applications | Source |
|---|---|---|
| `desktop` | Communication + audio | Official Arch repositories |
| `communication` | Firefox | Official Arch repositories |
| `audio` | EasyEffects, qpwgraph, Guitarix, Calf | Official Arch repositories |
| `gaming` | Steam, RPCS3, Prism Launcher | Official Arch repositories |
| `external` | Discord, Spotify, Whatsie, REAPER, Heroic Games Launcher | AUR; opt-in only |
| `full` | All profiles | Mixed; AUR opt-in required |

AUR packages execute third-party build scripts. They are excluded by default, require `--allow-aur`, and require `paru` to be installed already. The installer runs `paru` as the normal user, never as root, and does not automatically install helpers or add third-party repositories. Review PKGBUILDs and their dependencies before approving an AUR transaction.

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
- **M1 — Application integration:** implementation in alpha; awaiting CI acceptance.
- **M2 — Physical hardware integration:** baseline verified; remaining acceptance evidence documented in `docs/milestones.md`.
- **M3 — Recovery and diagnostics.**
- **M4 — Control Center and System Manager.**
- **M5 — Visual refinement.**
- **M6 — Wallpaper system.**
