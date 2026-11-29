# Milestones and Acceptance Gates

| Milestone | Scope | Exit evidence | Status |
|---|---|---|---|
| M0 | Repository scaffold, safe scripts, manifests, static tests and hosted CI | CI green; scripts reviewed; new private repo exists | Scaffold built locally; publication blocked by connector capability |
| M1 | Clean Arch installation in disposable VM | Two clean install runs; reboot/login; logs and VM recipe committed | Pending |
| M2 | Workstation hardware integration | GPU/Vulkan, 155 Hz mode, audio, network, keyboard and storage checks | Pending; host inventory unavailable to this session |
| M3 | Approved applications | Install/launch/update tests for each application | Pending |
| M4 | Backup, recovery, rollback and diagnostics | Restore drill and failed-update rollback evidence | Pending |
| M5 | Control Center and System Manager | GUI tests, privilege boundaries and recovery tests | Pending |
| M6 | Dark-fantasy visual refinement | Performance and accessibility checks | Pending |
| M7 | Wallpaper system | Independent, non-AI source and palette tests | Deferred |

## Release policy

- `0.x.y` is pre-1.0 and may change, but must remain non-destructive by default.
- `1.0.0` requires all M1/M2 critical acceptance tests, documented recovery, and no unresolved critical/high-severity defects.
- A failed required test blocks a stable release. A waiver must be explicit, scoped, dated and documented; it cannot waive data-loss protections.
