# M1 Application Integration — CI Evidence

**Project version:** `0.1.0-alpha.9`  
**Validated commit:** `514825e7919b3af9d815d7f719ef396644bb53a3`  
**Date:** 2026-11-29

## Results

| Check | Result | Evidence |
|---|---|---|
| Manifest and safety validation | Passed | [Static validation run](https://github.com/sunxsaturn/arch-hyprland-desktop/actions/runs/46294959761) |
| Automated unit tests | Passed, 22 tests | Same static validation run |
| Shell syntax | Passed | Same static validation run |
| Application profile availability preflight | Passed | [Physical CI run](https://github.com/sunxsaturn/arch-hyprland-desktop/actions/runs/46294959794) |
| Dependency resolution preflight | Passed | Same physical CI run |
| Installer component dry-runs | Passed | Same physical CI run |

The default `desktop` profile preflight reported Firefox as already installed and EasyEffects, qpwgraph, Guitarix and Calf as planned. Package availability and print-only dependency resolution passed.

## Safety boundary

- No application installation or package transaction was run.
- No `install.sh --apply` was run.
- No reboot, logout, service change, configuration deployment or disk operation was initiated.
- The existing Hyprland configuration and backup behavior were left unchanged.
- `/mnt/storage` was not accessed.
- CI ran on the configured physical self-hosted runner; no GitHub-hosted or VM runner was introduced.

## Remaining acceptance work

The clean-install path has not been validated. Actual application installation and launch checks must be performed only on a separate clean Arch installation or after explicit user approval; they are not inferred from this CI evidence.
