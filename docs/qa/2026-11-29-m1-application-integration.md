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

## Alpha.60 — native-first source-integrity revalidation (pending)

The Alpha.9 evidence above records the original application-profile implementation,
not a clean-install or end-to-end compatibility acceptance. Alpha.60 strengthens
source validation before the installer can proceed:

- The base installer rejects Pacman repositories outside `core`, `extra` and
  `multilib`, checks every base-manifest package against the enabled official sync
  databases, and refuses a base package target listed as foreign.
- Application preflight checks each declared native package against its exact
  official repository even when already installed and rejects foreign native targets.
- Flatpak fallbacks require the official Arch Flatpak package, the canonical
  system-wide Flathub remote only, and Flathub origin for already-installed fallback
  applications. The no-Flatpak-yet clean-install path is treated as planned only
  when official `extra/flatpak` is available.
- `install.sh --dry-run` no longer invokes the base package dry-run through sudo.

**Validation status:** automated runner validation and physical live-machine M1
acceptance are pending. No application installation, package transaction, system
upgrade, service change, mount operation or reboot has been run as part of Alpha.60.
These source-policy checks do not prove a package's historical provenance or
application runtime compatibility. A successful clean-install and app-by-app
compatibility assessment remain separate gates.
