# Arch Hyprland Desktop

A reliability-first, reproducible Arch Linux + Hyprland desktop for the owner's everyday workstation. **GitHub is the source of truth.**

> **Status:** `0.1.0-alpha.5` — the base package manifest and Hyprland Lua configuration are deployed on bare-metal Arch. SDDM login succeeds, with Waybar and Kitty visible. The unified installer is available as a single-command entry point, but a clean-system end-to-end install is not yet verified. A safe nested-Hyprland test harness is now included; its live rendering/input acceptance run is still pending. This alpha is not a production release.

## Quick installation

On a clean Arch installation, paste this as one command:

```bash
sudo pacman -S --needed git && git clone --depth=1 https://github.com/sunxsaturn/arch-hyprland-desktop.git "$HOME/arch-hyprland-desktop" && cd "$HOME/arch-hyprland-desktop" && bash install.sh --apply
```

The installer asks for confirmation, upgrades the system and installs the curated official-repository package manifest, backs up and deploys the Hyprland Lua configuration, and enables SDDM. It does not reboot automatically.

To inspect the planned changes without applying them, run `bash install.sh --dry-run`.

## Nested Hyprland test

From a terminal inside the working Hyprland desktop:

```bash
bash scripts/host/test-nested-hyprland.sh --dry-run
bash scripts/host/test-nested-hyprland.sh
```

The test opens a second Hyprland session as a window inside the current desktop. It uses isolated temporary runtime/config/cache/state directories, never replaces the parent configuration, and checks that the parent compositor responds after the nested session exits. In the nested window, test Kitty keyboard input, pointer movement and window management. Close only the nested session with SUPER+SHIFT+Q. See [the acceptance procedure](docs/qa/nested-hyprland-test.md).

## Safety guarantees

- No project installation script partitions, formats, repartitions, or mounts disks.
- `/mnt/storage` is a protected path and is never modified by project scripts.
- The package installer runs only on Arch Linux and requires explicit `--apply` plus interactive confirmation.
- The Hyprland config deployer refuses root, symlink destinations and targets under `/mnt/storage`, and backs up an existing regular config before replacing it.
- The unified installer runs as the normal desktop user and invokes privileged steps only through `sudo`.
- The foundation uses official Arch repositories; no AUR helper or third-party package source is required.
- Static CI runs on the physical Arch workstation's restricted self-hosted runner for trusted pushes to `main` only. Pull requests and fork code never execute on that machine. See [runner security](docs/runner-security.md).

## Repository layout

```text
.github/workflows/   Main-only self-hosted CI
config/              Desktop defaults and Hyprland configurations
docs/                Architecture, safety, installation and QA policy
docs/qa/             Dated acceptance evidence and test procedures
manifests/           Curated official-repository package manifests
scripts/ci/          Static validation
scripts/host/        Read-only inventory and nested-session validation
scripts/install/     Package and user-config setup components
tests/               Standard-library automated tests
install.sh           Unified installation entry point
```

The Hyprland 0.57+ Lua baseline is `config/hyprland/hyprland.lua`. Older `.conf` examples are retained as reference material and are not the deployed session configuration.

## Milestones

- **M0 — Infrastructure scaffold:** repository, safety policies, manifests, tests and main-branch CI.
- **M1 — Bare-metal foundation:** base packages, SDDM login, Hyprland session and core desktop launch.
- **M2 — Nested compositor and hardware validation:** safe nested Hyprland test, AMD graphics/Vulkan, display mode, networking, audio, keyboard and storage.
- **M3 — Application integration:** approved communication, production and gaming applications.
- **M4 — Reliability tools:** backup, rollback, diagnostics and guided recovery.
- **M5 — Control Center and System Manager.**
- **M6 — Visual refinement.**
- **M7 — Wallpaper system.**

Historical VM evidence remains archived for traceability only. The active validation strategy is bare-metal plus nested Hyprland; VM-based validation is not part of the current plan.
