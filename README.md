# Arch Hyprland Desktop

A reliability-first, reproducible Arch Linux + Hyprland desktop for the owner's everyday workstation. **GitHub is the source of truth.**

> **Status:** `0.1.0-alpha.7` — the base package manifest and Hyprland Lua configuration have been deployed on bare-metal Arch. The first SDDM-to-Hyprland login succeeded, with Waybar and Kitty visible. The physical workstation has validated AMD graphics/Vulkan, 2560×1440 at 155 Hz, audio services, networking, US-International keyboard with Num Lock, and persistent Wake-on-LAN. The Kingston SATA data SSD is mounted and verified through `/etc/fstab`. The unified installer now includes an explicit UUID allowlist for persistent data-disk mounting. Main-only Physical CI has been added for non-privileged tests on the physical self-hosted runner; its first successful run and clean-install validation remain outstanding. Storage mounting now refuses non-empty targets and validates a temporary fstab before replacing the live file. This alpha is not a production release.

## Quick installation

On a clean Arch installation, paste this as one command:

```bash
sudo pacman -S --needed git && git clone --depth=1 https://github.com/sunxsaturn/arch-hyprland-desktop.git "$HOME/arch-hyprland-desktop" && cd "$HOME/arch-hyprland-desktop" && bash install.sh --apply
```

The installer asks for confirmation, upgrades the system and installs the curated official-repository package manifest, backs up and deploys the Hyprland Lua configuration, configures persistent magic-packet Wake-on-LAN for the reference wired interface `enp8s0`, enables Num Lock by default in Hyprland, configures the explicitly allowlisted Kingston SATA data SSD for automatic mounting at boot, and enables NetworkManager, Bluetooth and SDDM for the next boot. Service enablement does not start or stop services in the current session. It does not reboot automatically.

The storage allowlist is `manifests/storage-mounts.tsv`. It identifies the reference data SSD by filesystem UUID and mounts it at `/mnt/SSD SATA` using ext4 with `noatime,nofail` and a bounded device timeout. Root and boot filesystems remain managed by the operating-system installation. Additional data disks must be explicitly inventoried and allowlisted; the installer never guesses mount targets for unknown devices.

Wake-on-LAN is applied by a systemd oneshot unit tied to the `enp8s0` device. The installer verifies that the interface exists and advertises magic-packet support before enabling the unit. Firmware/UEFI Wake-on-LAN support must also be enabled on the motherboard; the machine must remain connected to wired Ethernet and receive standby power.

To inspect the planned changes without applying them, run `bash install.sh --dry-run`.

## Safety guarantees

- No project installation script partitions, formats, repartitions, repairs, or performs filesystem checks that modify disks.
- Data-disk mounting is restricted to explicit UUID-to-target mappings in `manifests/storage-mounts.tsv`; unknown devices are never auto-mounted.
- `/mnt/storage` is an absolute protected boundary: project scripts never access, mount over, unmount, or modify it. The storage installer rejects that path and descendants.
- The storage installer backs up `/etc/fstab`, validates the complete table with `findmnt --verify`, uses UUIDs rather than unstable device names, and uses `nofail` with a bounded device timeout.
- The package installer runs only on Arch Linux and requires explicit `--apply` plus interactive confirmation.
- The Hyprland config deployer refuses root, symlink destinations and targets under `/mnt/storage`, and backs up an existing regular config before replacing it.
- Hyprland enables Num Lock by default at session startup.
- The unified installer runs as the normal desktop user and invokes privileged steps only through `sudo`.
- The foundation uses official Arch repositories; no AUR helper or third-party package source is required.
- CI runs only for trusted pushes to `main` on a restricted, unprivileged self-hosted runner. It does not run pull-request or fork code. See [runner security](docs/runner-security.md).

## Continuous integration

The `Physical CI` workflow runs only on trusted pushes to `main` on the restricted physical self-hosted runner. It validates manifests, runs automated tests, checks shell syntax and exercises installer dry-runs without root privileges. It never applies the installer or modifies disks and services. Pull requests and fork code are not executed on the self-hosted runner.

## Repository layout

```text
.github/workflows/   Main-branch-only CI
config/              Desktop defaults and Hyprland configurations
docs/                Architecture, safety, installation and QA policy
docs/qa/             Dated acceptance evidence
manifests/           Curated package and storage allowlists
scripts/ci/          Static validation
scripts/host/        Read-only workstation inventory
scripts/install/     Package, user-config, Wake-on-LAN and storage setup
systemd/             System services installed by the project
tests/               Standard-library automated tests
install.sh           Unified installation entry point
```

The Hyprland 0.57+ Lua baseline is `config/hyprland/hyprland.lua`. Older `.conf` examples are retained as reference material and are not the deployed session configuration.

## Milestones

- **M0 — Infrastructure scaffold:** repository, safety policies, manifests, tests and main-branch CI.
- **M1 — Bare-metal foundation:** base packages, SDDM login, Hyprland session and core desktop launch.
- **M2 — Physical hardware validation:** AMD graphics/Vulkan, display mode, Wake-on-LAN, networking, audio, keyboard and storage validation.
- **M3 — Application integration:** approved communication, production and gaming applications.
- **M4 — Reliability tools:** backup, rollback, diagnostics and guided recovery.
- **M5 — Control Center and System Manager.**
- **M6 — Visual refinement.**
- **M7 — Wallpaper system.**
