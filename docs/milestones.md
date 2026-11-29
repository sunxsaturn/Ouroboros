# Milestones and Acceptance Gates

| Milestone | Scope | Exit evidence | Status |
|---|---|---|---|
| M0 | Repository scaffold, safe scripts, manifests, static tests and CI | Main-branch static CI passed | Complete |
| M1 | Bare-metal Arch foundation | Base packages installed; SDDM login; Hyprland, Waybar and Kitty visibly running | Complete: first bare-metal login confirmed |
| M2 | Nested compositor and workstation hardware integration | Nested Hyprland launches/exits without disrupting parent session; GPU/Vulkan, display, audio, network, keyboard and storage checks | In progress |
| M3 | Approved applications | Install/launch/update tests for each application | Pending |
| M4 | Backup, recovery, rollback and diagnostics | Restore drill and failed-update rollback evidence | Pending |
| M5 | Control Center and System Manager | GUI tests, privilege boundaries and recovery tests | Pending |
| M6 | Dark-fantasy visual refinement | Performance and accessibility checks | Pending |
| M7 | Wallpaper system | Independent, non-AI source and palette tests | Deferred |

## Release policy

- `0.x.y` is pre-1.0 and may change, but must remain non-destructive by default.
- `1.0.0` requires all critical M1/M2 acceptance tests, documented recovery, and no unresolved critical/high-severity defects.
- A green static CI is not a working-desktop claim. End-to-end and physical-hardware claims require recorded evidence.
- A failed required test blocks a stable release. A waiver must be explicit, scoped, dated and documented; it cannot waive data-loss protections.
