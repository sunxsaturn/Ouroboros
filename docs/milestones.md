# Milestones and Acceptance Gates

| Milestone | Scope | Exit evidence | Status |
|---|---|---|---|
| M0 | Installer foundation, safety policies, tests and physical-runner CI | Main-branch CI passes; physical desktop boots into Hyprland | Complete |
| M1 | Initial application-profile integration | Profile/schema tests and physical-runner checks | Complete: initial implementation validated |
| M1.1 | Native-first application layer | Repository-qualified `core`/`extra`/`multilib` packages; Flathub fallback prevalidated before native install; AUR forbidden; permissions, updates and physical compatibility tested | In progress — implementation and CI validated; clean-install and compatibility acceptance remain |
| M2 | Physical workstation hardware integration | AMD GPU/Vulkan, display, audio, network, keyboard and persistent WOL checks | In progress — desktop boot and physical-runner CI confirmed; recorded hardware evidence, end-to-end audio and external magic-packet wake test remain |
| M3 | Backup, recovery, rollback and diagnostics | Backup restore drill and failed-update rollback evidence | Pending |
| M4 | Control Center and System Manager | GUI tests, privilege boundaries and recovery tests | Pending |
| M5 | Dark-fantasy visual refinement | Performance and accessibility checks | Pending |
| M6 | Wallpaper system | Independent, non-AI source and palette tests | Deferred |

## M1.1 — Native-first application layer

This is a major project priority and a strict project rule:

1. Prefer native application packages from the official Arch Linux repositories.
2. Use Flatpak from Flathub only when no suitable official native package is available.
3. Never use the AUR: no AUR helpers, PKGBUILDs, `makepkg`-based AUR builds or third-party native repositories.
4. Native application packages are installed directly with pacman; no package helper is permitted.
5. Flatpak itself is installed from the official Arch repositories only when a selected fallback requires it.
6. Use one fixed Flathub remote and explicit app IDs/branches.
7. No sandbox permissions are broadened automatically. Every required permission must be justified and tested.

The application manifest permits only `official` and `flatpak` sources. Unknown sources, including `aur`, are rejected. If an official package is unavailable and no Flatpak fallback is explicitly declared, preflight blocks rather than searching for an AUR package.

Acceptance requires deterministic manifest validation, clean-install bootstrap, official package availability checks, app/branch verification, update behavior, explicit user approval, reproducible CI coverage and physical testing of audio, GPU, gamepad, external library and desktop integration. Green unit-test and preflight runs validate automation, not complete application compatibility.

## Project boundary

This is a physical-workstation project. Virtual machines, nested compositors and VM-based acceptance tests are out of scope. CI runs non-destructive checks on the dedicated, restricted self-hosted runner; physical hardware acceptance is performed on the actual workstation with read-only checks wherever possible.

## Release policy

- `0.x.y` is pre-1.0 and must remain non-destructive by default.
- `1.0.0` requires critical M0/M1/M1.1/M2 acceptance tests, documented recovery and no unresolved critical/high-severity defects.
- A green static CI is not a working-desktop claim. End-to-end and physical-hardware claims require recorded evidence.
- A failed required test blocks a stable release. A waiver must be explicit, scoped, dated and documented; it cannot waive data-loss protections.
