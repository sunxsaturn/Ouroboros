# Arch Hyprland Desktop

A reliability-first, reproducible Arch Linux + Hyprland desktop for the owner's everyday workstation. GitHub is the source of truth. The initial release is deliberately small: a safe Arch post-install package baseline, minimal Hyprland configuration, read-only host discovery, and hosted CI checks.

> **Status:** `0.1.0-alpha.1` — foundation scaffold. This is not an installer release and has not yet been tested on the owner's workstation or on a clean Arch VM.

## Safety guarantees

- Existing repositories and branches are not modified by this project.
- No disk is partitioned, formatted, repartitioned, or mounted by the included installation script.
- `/mnt/storage` is a protected path and is never read for file content or modified by project scripts.
- The host inventory script is read-only and does not require `sudo`.
- The package installer runs only on Arch Linux, defaults to a plan-only mode, and requires an explicit `--apply` plus an interactive `pacman` confirmation to install packages.
- No AUR helper or third-party package source is used in the foundation.
- CI uses GitHub-hosted runners only. No self-hosted job is enabled until the security boundary is deployed and verified.

## First steps

1. Read [the architecture](docs/architecture.md), [the storage policy](docs/storage-safety.md), and [runner security](docs/runner-security.md).
2. On the Debian workstation, run the read-only inventory script: `bash scripts/host/collect-baseline.sh`. Review its output before sharing it.
3. Publish this directory as a **new private** repository using `bash scripts/github/publish-private-repository.sh`. The script stops if that repository name already exists; it never pushes to an existing remote.
4. Use the official Arch ISO and a disposable QEMU/KVM disk for installation testing. Do not run the Arch installer against a physical disk as part of this milestone.

## Repository layout

```text
.github/workflows/   Hosted CI; no self-hosted execution yet
config/              Minimal desktop defaults and Hyprland examples
docs/                Architecture, safety, installation and QA policy
manifests/            Curated official-repository package manifests
scripts/ci/           Static validation
scripts/host/         Read-only workstation inventory
scripts/install/      Explicit, non-partitioning Arch package setup
scripts/github/       Safe first publication to a new private repository
tests/                Standard-library automated tests
```

## Milestones

- **M0 — Infrastructure scaffold:** repository bootstrap, policies, manifests, tests, hosted CI.
- **M1 — Arch VM baseline:** clean install, repeat install, reboot/login, session and recovery checks.
- **M2 — Physical hardware:** AMD graphics/Vulkan, 2560×1440@155 Hz mode verification, networking, audio, keyboard and storage validation.
- **M3 — Application integration:** approved communication, production and gaming applications.
- **M4 — Reliability tools:** backup, rollback, diagnostics and guided recovery.
- **M5 — Control Center and System Manager.**
- **M6 — Visual refinement.**
- **M7 — Wallpaper system.**

A milestone is not complete until its acceptance evidence is committed under `docs/qa/` or attached to a release. See [milestones](docs/milestones.md).
