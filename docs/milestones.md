# Milestones and Acceptance Gates

| Milestone | Scope | Exit evidence | Status |
|---|---|---|---|
| M0 | Repository scaffold, safe scripts, manifests, static tests and CI | Private repository exists; main-branch CI passed | Complete |
| M1 | Clean Arch installation in disposable VM | Two clean install runs; reboot/login; session and recovery evidence | In progress: first install and independent offline recovery boot/shutdown passed; second clean installation remains |
| M2 | Workstation hardware integration | GPU/Vulkan, 155 Hz mode, audio, network, keyboard and storage checks | Pending; physical-hardware acceptance not yet performed |
| M3 | Approved applications | Install/launch/update tests for each application | Pending |
| M4 | Backup, recovery, rollback and diagnostics | Restore drill and failed-update rollback evidence | Pending |
| M5 | Control Center and System Manager | GUI tests, privilege boundaries and recovery tests | Pending |
| M6 | Dark-fantasy visual refinement | Performance and accessibility checks | Pending |
| M7 | Wallpaper system | Independent, non-AI source and palette tests | Deferred |

## Release policy

- `0.x.y` is pre-1.0 and may change, but must remain non-destructive by default.
- `1.0.0` requires all M1/M2 critical acceptance tests, documented recovery, and no unresolved critical/high-severity defects.
- A green static CI is not a working-desktop claim. End-to-end and physical-hardware claims require recorded evidence.
- A failed required test blocks a stable release. A waiver must be explicit, scoped, dated and documented; it cannot waive data-loss protections.
