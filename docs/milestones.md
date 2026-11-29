# Milestones and Acceptance Gates

| Milestone | Scope | Exit evidence | Status |
|---|---|---|---|
| M0 | Installer foundation, safety policies, tests and physical-runner CI | Main-branch CI passes; physical desktop boots into Hyprland | Complete |
| M1 | Initial application-profile integration | Profile/schema tests and physical-runner checks | Complete: initial implementation validated |
| M1.1 | Flatpak-only user application layer | All app IDs/branches validated; no native app packages; permissions, updates and physical compatibility tested | In progress — major priority |
| M2 | Physical workstation hardware integration | AMD GPU/Vulkan, display, audio, network, keyboard, storage and persistent WOL checks | Baseline verified; end-to-end audio playback and magic-packet wake test remain |
| M3 | Backup, recovery, rollback and diagnostics | Backup restore drill and failed-update rollback evidence | Pending |
| M4 | Control Center and System Manager | GUI tests, privilege boundaries and recovery tests | Pending |
| M5 | Dark-fantasy visual refinement | Performance and accessibility checks | Pending |
| M6 | Wallpaper system | Independent, non-AI source and palette tests | Deferred |

## M1.1 — Flatpak-only application layer

This is a major project priority and a strict project rule:

1. Every user-facing application, including stable Firefox, must be a Flatpak from Flathub.
2. Native Arch packages are permitted only for the OS, drivers, firmware, compositor, audio/network/system services, portals and Flatpak itself.
3. No AUR, helper, PKGBUILD or third-party native application repository may be used.
4. The installer uses one fixed Flathub remote and explicit app IDs/branches.
5. No sandbox permissions are broadened automatically. Every required permission must be justified and tested.

Acceptance requires deterministic manifest validation, clean-install bootstrap, app/branch verification, update behavior, explicit user approval, reproducible CI coverage and physical testing of audio, GPU, gamepad, external library and desktop integration. A green unit-test run alone does not establish application compatibility.

## Project boundary

This is a physical-workstation project. Virtual machines, nested compositors and VM-based acceptance tests are out of scope. CI runs non-destructive checks on the dedicated, restricted self-hosted runner; physical hardware acceptance is performed on the actual workstation with read-only checks wherever possible.

## Release policy

- `0.x.y` is pre-1.0 and must remain non-destructive by default.
- `1.0.0` requires critical M0/M1/M1.1/M2 acceptance tests, documented recovery and no unresolved critical/high-severity defects.
- A green static CI is not a working-desktop claim. End-to-end and physical-hardware claims require recorded evidence.
- A failed required test blocks a stable release. A waiver must be explicit, scoped, dated and documented; it cannot waive data-loss protections.
