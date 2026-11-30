# Arch Hyprland Desktop

A reliability-first, reproducible Arch Linux + Hyprland desktop. **GitHub is the source of truth.**

> **Supported installer:** the canonical `install.sh` launcher fetches version `0.1.0-alpha.61` from `m1/native-first-acceptance-alpha.60-stack`. The default `main` branch contains an earlier development snapshot; do not use its older direct-clone instructions or invoke its legacy `install.sh` for a new workstation. The Alpha.61 complete application set still requires fresh clean-install/runtime compatibility validation and this alpha is not a production release.

## Package delivery policy

**Priority 1 — native official Arch packages. Priority 2 — Flatpak from the official Flathub remote. AUR is never permitted.**

The supported installer selects one fixed complete workstation application set. Suitable native packages are installed from official Arch repositories; Flathub is used only for explicitly declared fallback applications. No AUR helper, PKGBUILD, AUR build, or third-party native repository is permitted. The fixed set includes Flatpak as a required base package, validates the approved Flathub remote and fallback app IDs, and does not silently widen sandbox permissions.

## Supported installation

On the target Arch Linux installation, open a terminal as your normal desktop user (not root) and run this exact command:

```bash
curl -fsSL https://raw.githubusercontent.com/sunxsaturn/arch-hyprland-desktop/install/install.sh | bash
```

This is the **only supported default installation command**. The launcher installs its Git/Python prerequisites, creates a unique fresh checkout, fetches the pinned installer source branch, validates it, and starts the complete apply workflow as the normal desktop user. It preserves all existing project folders and connects the installer's confirmation prompt to the real TTY.

Run the command as your normal desktop user from an interactive terminal. The current user must have a writable home directory under `/home` and working `sudo` access. Do not prefix the command with `sudo` or open a root shell. The installer first prints an application preflight report; that list is not the completed installation. At the later `Continue? [y/N]` prompt, enter `y` to begin the complete transaction.

See [the installation and troubleshooting guide](docs/installation.md) for the exact stages, prerequisites, recovery guidance, and safety boundaries.

## Complete fixed workstation application set

Every normal installation selects all 15 declared applications automatically. There are no profiles, optional groups, or application-selection choices.

| Application | Delivery |
|---|---|
| Firefox stable | Official Arch `extra/firefox` |
| EasyEffects | Official Arch `extra/easyeffects` |
| qpwgraph | Official Arch `extra/qpwgraph` |
| Guitarix | Official Arch `extra/guitarix` |
| Calf plugins | Official Arch `extra/calf` |
| Steam 32-bit Mesa support | Official Arch `multilib/lib32-mesa` |
| Steam 32-bit Vulkan/RADV support | Official Arch `multilib/lib32-vulkan-radeon` |
| Steam | Official Arch `multilib/steam` |
| Prism Launcher | Official Arch `extra/prismlauncher` |
| Spotify launcher | Official Arch `extra/spotify-launcher` |
| REAPER | Official Arch `extra/reaper` |
| RPCS3 | Flathub fallback |
| Heroic Games Launcher | Flathub fallback |
| Discord | Flathub fallback |
| Whatsie | Flathub fallback |

The install transaction also configures the declared base audio/system components, Wake-on-LAN and core services, and only explicitly allowlisted data disks. It never partitions or formats disks, never accesses or modifies `/mnt/storage`, and never reboots automatically.

## Backup and recovery (initial M3 foundation)

The maintenance tool snapshots only the project-managed Hyprland Lua configuration, stores snapshots under `~/.local/share/arch-hyprland-desktop/backups`, and verifies SHA-256 checksums. It never runs with `sudo`. Restore is plan-only by default; `--apply` is required to write the allowlisted file. See [M3 backup and recovery](docs/maintenance/m3-backup-recovery.md) and [M2 hardware acceptance](docs/qa/m2-hardware-acceptance.md). This initial tool is not a whole-system backup and does not back up packages, secrets, application data, system configuration or external volumes.
