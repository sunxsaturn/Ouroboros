# Arch Hyprland Desktop

A reliability-first, reproducible Arch Linux + Hyprland desktop for the owner's everyday workstation. **GitHub is the source of truth.** The project is currently in its foundation and VM-validation phase.

> **Status:** `0.1.0-alpha.3` — the clean Hyprland Lua baseline and guarded config-deployment helper have been applied and interactively validated in a disposable Arch VM. An independent offline recovery copy has also booted through UEFI, SDDM and Hyprland; Waybar autostart and the Kitty/Fuzzel/Thunar shortcuts were visually confirmed, followed by clean shutdown and post-test disk-integrity checks. M1 remains open pending a second independent clean installation. This is not yet a production installer or a hardware-validated desktop release.

## Safety guarantees

- Existing repositories and branches are not modified by this project.
- No project installation script partitions, formats, repartitions, or mounts disks.
- `/mnt/storage` is a protected path and is never read for file content or modified by project scripts.
- The host inventory script is read-only and does not require `sudo`.
- The package installer runs only on Arch Linux, defaults to plan-only mode, and requires explicit `--apply` plus interactive pacman confirmation.
- The Hyprland config deployer defaults to dry-run, refuses root, symlink destinations and targets under `/mnt/storage`, and backs up an existing regular config before replacing it.
- The foundation uses official Arch repositories; no AUR helper or third-party package source is required.
- CI runs only for trusted pushes to `main` on a restricted, unprivileged self-hosted runner. It does not run pull-request or fork code. See [runner security](docs/runner-security.md).
- The self-hosted runner is a hardened native service on the workstation, **not** an ephemeral VM. Its current limitations are documented; do not run untrusted code on it.

## Getting started

This repository already exists as a private repository: [sunxsaturn/arch-hyprland-desktop](https://github.com/sunxsaturn/arch-hyprland-desktop).

1. Read [the architecture](docs/architecture.md), [storage safety](docs/storage-safety.md), and [runner security](docs/runner-security.md).
2. Clone this repository on the intended Arch system.
3. Run the read-only inventory script: `bash scripts/host/collect-baseline.sh`. Review its output before sharing it.
4. Test installation and recovery only inside a disposable QEMU/KVM guest. Do not run the Arch installer against a physical disk as part of this milestone.

## Repository layout

```text
.github/workflows/   Main-branch-only CI
config/              Desktop defaults and Hyprland configurations
docs/                Architecture, safety, installation and QA policy
docs/qa/             Dated acceptance evidence
manifests/           Curated official-repository package manifests
scripts/ci/          Static validation
scripts/host/        Read-only workstation inventory
scripts/install/     Explicit package and user-config setup
scripts/github/      Safe first-publication helper
tests/               Standard-library automated tests
```

The validated Hyprland 0.57+ Lua baseline is `config/hyprland/hyprland.lua`. The older `.conf` examples are retained as reference material and are not the tested Lua session configuration.

## Milestones

- **M0 — Infrastructure scaffold:** repository, safety policies, manifests, tests and main-branch CI.
- **M1 — Arch VM baseline:** repeatable install, reboot/login, session validation and recovery checks.
- **M2 — Physical hardware:** AMD graphics/Vulkan, 2560×1440@155 Hz, networking, audio, keyboard and storage validation.
- **M3 — Application integration:** approved communication, production and gaming applications.
- **M4 — Reliability tools:** backup, rollback, diagnostics and guided recovery.
- **M5 — Control Center and System Manager.**
- **M6 — Visual refinement.**
- **M7 — Wallpaper system.**

The VM evidence is in [docs/qa/2026-11-28-vm-smoke-test.md](docs/qa/2026-11-28-vm-smoke-test.md). The first installation and independent offline recovery drill have passed; M1 remains open until a second clean installation is recorded. The recovered guest images remain offline until their copied GitHub CLI credentials are revoked and removed. See [milestones](docs/milestones.md).
