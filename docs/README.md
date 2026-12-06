# Ouroboros documentation

This index is the entry point for the supported Ouroboros 1.4.1 product. The README explains the project at a glance; the documents below describe its installation, features, safety boundaries and verification evidence.

## Start here

1. [Product overview and complete feature inventory](product-overview.md) — what ships in a fresh install, how the pieces fit together, and what is deliberately out of scope.
2. [Supported installation](installation.md) — supported one-command installer, preflight and apply behavior.
3. [First-session guide](first-session-guide.md) — settings, wallpaper, keyboard, mouse, power menu and application workflows.
4. [Maintenance mode](maintenance-mode.md) — feature freeze, accepted changes, support expectations and release policy.
5. [Release history](../CHANGELOG.md) — version index and the current stable release.

## Product and design

- [System architecture](architecture.md)
- [Complete workstation applications](applications.md)
- [Settings and visual customization](m5-visual-customization.md)
- [Control Center](m4-control-center.md)
- [Wallpaper system](m6-wallpaper-system.md)
- [Wallpaper accent coverage and application compatibility](appearance-accent-coverage.md)
- [Control Center theme previews](control-center-theme-previews.md)
- [Installation strategy](installation-strategy.md)

## Hardware, storage and safety

- [Physical hardware baseline](hardware-baseline.md) — target specification and read-only baseline collection.
- [Storage safety](storage-safety.md) — discovery, UUID mounts, exclusions and non-destructive boundaries.
- [Runner security](runner-security.md) — physical runner trust boundary and hardening.
- [Physical runner setup](qa/physical-runner.md) — registration and operation on the owner’s Hyprland desktop.
- [M3 backup and recovery](maintenance/m3-backup-recovery.md) — exact snapshot/restore scope and limitations.
- [Security policy](../SECURITY.md)

## Quality assurance and acceptance evidence

- [Quality-assurance strategy](quality-assurance.md)
- [Project milestones](milestones.md)
- [Clean reinstall rehearsal](qa/clean-reinstall-rehearsal.md)
- [M1/M1.1 complete-install and application acceptance](qa/m1-complete-install-acceptance.md)
- [M2 hardware acceptance](qa/m2-hardware-acceptance.md)
- [M5 Settings acceptance](qa/m5-live-settings-acceptance.md)
- [M5/M6 desktop acceptance](qa/m5-m6-desktop-acceptance.md)
- [Physical workstation acceptance record](qa/physical-workstation-acceptance-2026-11-30.md)
- [Clean-install package acceptance record](qa/clean-install-package-acceptance-2026-11-30.md)
- [Virtual-machine smoke test](qa/2026-11-28-vm-smoke-test.md) — historical only; not physical acceptance evidence.

## Governance and maintenance

- [Maintenance mode](maintenance-mode.md)
- [Repository governance](repository-governance.md) — recommended main-branch rules; verify the live GitHub settings separately.
- [Contributing rules](../CONTRIBUTING.md)
- [Security reporting](../SECURITY.md)
- [Support and troubleshooting](../SUPPORT.md)

## Versioned release notes

- [Ouroboros 1.4.1 — visual synchronization and reliability hardening](releases/1.4.1.md)
- [Ouroboros 1.4.0 — 125% desktop scaling with game-output safeguards](releases/1.4.0.md)
- [Ouroboros 1.3.3 — Image Viewer Trash confirmation fix](releases/1.3.3.md)
- [Ouroboros 1.3.2 — Recoverable Image Viewer deletion](releases/1.3.2.md)
- [Ouroboros 1.3.1 — Folder-aware Image Viewer navigation](releases/1.3.1.md)
- [Ouroboros 1.3.0 — Waybar audio controls and Image Viewer](releases/1.3.0.md)
- [Ouroboros 1.2.3 — session-wide Wayland application compatibility](releases/1.2.3.md)
- [Ouroboros 1.2.2 — complete fresh-install release](releases/1.2.2.md)
- [Ouroboros 1.2.1](releases/1.2.1.md)
- [Ouroboros 1.2.0](releases/1.2.0.md)
- [Ouroboros 1.1.9](releases/1.1.9.md)
- [Ouroboros 1.1.1–1.1.8](releases/) — individual version files are listed in the releases directory.
- [Ouroboros 1.0.0](releases/1.0.0.md) — original stable-scope acceptance record.

## Documentation conventions

- The root `VERSION` file is authoritative for the current product version.
- `docs/releases/<version>.md` is the release note for that version.
- A green portable test does not prove physical desktop behavior. Claims about the live desktop require physical acceptance evidence.
- User-specific paths and hardware details in historical records are examples or owner-reported targets; inspect the current host before acting on them.
