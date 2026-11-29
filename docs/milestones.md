# Milestones and Acceptance Gates

| Milestone | Scope | Exit evidence | Status |
|---|---|---|---|
| M0 | Repository scaffold, safe scripts, manifests, automated tests and physical-runner CI | Main-only CI completes successfully on the self-hosted Arch runner | In progress: workflow added; first run pending |
| M1 | Bare-metal Arch foundation | Base packages installed; SDDM login; Hyprland, Waybar and Kitty visibly running | Complete: physical login confirmed |
| M2 | Physical workstation hardware integration | AMD GPU/Vulkan, display, audio stack, network, keyboard, storage and persistent WOL checks | In progress: all listed baselines verified; end-to-end audio playback and magic-packet wake test remain |
| M3 | Approved applications | Install, launch and update tests for each application | Pending |
| M4 | Backup, recovery, rollback and diagnostics on the physical workstation | Backup restore drill and failed-update rollback evidence | Pending |
| M5 | Control Center and System Manager | GUI tests, privilege boundaries and recovery tests | Pending |
| M6 | Dark-fantasy visual refinement | Performance and accessibility checks | Pending |
| M7 | Wallpaper system | Independent, non-AI source and palette tests | Deferred |

## Project boundary

This is a physical-workstation project. Virtual machines, nested compositors and VM-based acceptance tests are out of scope. CI runs non-destructive checks on the dedicated, restricted self-hosted runner; physical hardware acceptance is performed on the actual workstation with read-only checks wherever possible.

## Release policy

- `0.x.y` is pre-1.0 and may change, but must remain non-destructive by default.
- `1.0.0` requires all critical M1/M2 acceptance tests, documented recovery, and no unresolved critical/high-severity defects.
- A green static CI is not a working-desktop claim. End-to-end and physical-hardware claims require recorded evidence.
- A failed required test blocks a stable release. A waiver must be explicit, scoped, dated and documented; it cannot waive data-loss protections.
