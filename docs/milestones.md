# Milestones and Acceptance Gates

| Milestone | Scope | Exit evidence | Status |
|---|---|---|---|
| M0 | Installer foundation, safety policies, tests and physical-runner CI | Main-branch CI passes; physical desktop boots into Hyprland | Complete |
| M1 | Application integration | Profile/schema tests, source preflight, dependency resolution, shell validation and physical-runner dry-run pass | Complete: both CI workflows passed; no applications were installed on the working desktop |
| M1.1 | Flatpak-first application delivery | Official Arch-first source policy, fixed Flathub remote, app-ID validation, sandbox/permission review, install and update tests | In progress |
| M2 | Physical workstation hardware integration | AMD GPU/Vulkan, display, audio, network, keyboard, storage and persistent WOL checks | Baseline verified; end-to-end audio playback and magic-packet wake test remain |
| M3 | Backup, recovery, rollback and diagnostics | Backup restore drill and failed-update rollback evidence | Pending |
| M4 | Control Center and System Manager | GUI tests, privilege boundaries and recovery tests | Pending |
| M5 | Dark-fantasy visual refinement | Performance and accessibility checks | Pending |
| M6 | Wallpaper system | Independent, non-AI source and palette tests | Deferred |

## M1.1 — Flatpak-first delivery

This is a major project priority, not an optional add-on. The source order is fixed:

1. Official Arch repositories for packages available there.
2. Flathub for desktop applications not available in the official Arch repositories.

Acceptance requires deterministic manifest validation, no arbitrary remotes or IDs, explicit user approval, safe first-run remote setup, app-ID verification, documented sandbox permissions, reproducible CI coverage and physical testing of audio, GPU, gamepad and desktop integration. A green unit-test run alone does not establish application compatibility.

## Project boundary

This is a physical-workstation project. Virtual machines, nested compositors and VM-based acceptance tests are out of scope. CI runs non-destructive checks on the dedicated, restricted self-hosted runner; physical hardware acceptance is performed on the actual workstation with read-only checks wherever possible.

## Release policy

- `0.x.y` is pre-1.0 and must remain non-destructive by default.
- `1.0.0` requires critical M0/M1/M1.1/M2 acceptance tests, documented recovery and no unresolved critical/high-severity defects.
- A green static CI is not a working-desktop claim. End-to-end and physical-hardware claims require recorded evidence.
- A failed required test blocks a stable release. A waiver must be explicit, scoped, dated and documented; it cannot waive data-loss protections.
