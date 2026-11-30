# M1 Application Integration — CI Evidence

> **Historical branch-specific evidence.** This report validates an early application-integration branch from 2026-11-29. Its Alpha.9 version, profile terminology and test counts are not the current manifest or current M1 acceptance state. The current application model is one fixed 15-application workstation set; see [the current application policy](../applications.md) and [milestones](../milestones.md).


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

At Alpha.9, the original `desktop` profile contained Firefox and the audio applications. The current Alpha.60 installer has since been changed to one fixed complete-workstation set containing every manifest entry; there are no user-selectable profiles.

## Safety boundary

- No application installation or package transaction was run.
- No `install.sh --apply` was run.
- No reboot, logout, service change, configuration deployment or disk operation was initiated.
- The existing Hyprland configuration and backup behavior were left unchanged.
- `/mnt/storage` was not accessed.
- CI ran on the configured physical self-hosted runner; no GitHub-hosted or VM runner was introduced.

## Remaining acceptance work

The clean-install path has not been validated. Actual application installation and launch checks must be performed only on a separate clean Arch installation or after explicit user approval; they are not inferred from this CI evidence.

## Alpha.60 — native-first source-integrity revalidation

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

**Physical CI #199 passed** on commit `8563035ad527d2225ab6e057ccf6b9831cb02ea3`:
175/175 automated tests, manifest validation (33 unique base packages), native-audio
preflight, shell syntax, project-update CLI smoke tests in a disposable home, and
installer component dry-runs. See [Physical CI #199](https://github.com/sunxsaturn/arch-hyprland-desktop/actions/runs/46335033180).

The consolidated read-only live-host acceptance is:
`python scripts/ci/host_m1_acceptance.py`.

It checks the active Arch user context, enabled official Pacman repositories, base
package presence/classification, declared native package availability, system
Flatpak remote/origin policy, and the base, desktop-app and unified installer
dry-runs. It emits counts and pass/fail statements only. It does not install or
upgrade packages, add a remote, modify services, mounts, boot or desktop
configuration, or write files.

## Alpha.60 — live-host acceptance passed (2026-11-29)

The user ran `python scripts/ci/host_m1_acceptance.py` on the active Arch desktop.
All checks passed:

- Normal non-root Arch desktop context.
- Pacman repositories restricted to official `core`, `extra` and `multilib`.
- All 33 base-manifest packages installed and none classified as foreign.
- All 11 native application targets available from their declared official repositories; one currently installed.
- System Flatpak policy inspection passed. Flatpak itself is not installed, so 0 of the 4 declared fallback applications were installed or origin-tested.
- Base, complete-workstation application and unified-installer dry-runs all remained plan-only.
- The acceptance script changed no package, repository, service, mount, boot or desktop configuration; wrote no files; and did not access `/mnt/storage`.

To make the new official `multilib` sync database available, the user enabled that repository in `/etc/pacman.conf` and ran a normal full `pacman -Syu`. Pacman upgraded only `sdl3-3.4.20-2`; the upgrade completed successfully. This environment preparation is separate from the read-only acceptance script.

The installer now contains one fixed complete-workstation application set: all 15 manifest entries are selected automatically, with no profile-selection option. The live acceptance established source availability and safe planning, not actual application installation or runtime compatibility. Only Firefox is currently installed from the application manifest; Flatpak is absent. A clean-install rehearsal and app-by-app runtime checks remain open.


## Alpha.61 — fixed complete workstation set

The manifest now declares exactly one application set. It contains all 15
application records, including all 11 native targets (Steam with AMD 32-bit
Mesa/RADV dependencies) and all four Flathub fallbacks. The unified installer,
application helper, project-update transaction, live-host acceptance and
physical CI workflow no longer accept a profile selector. Every invocation
previews or installs the same complete set.

Alpha.60's live source-validation result remains valid for host provenance and
dry-run safety. Alpha.61's changed manifest, command-line contracts, regression
suite and full-set preflight still require a fresh test run on the updated
branch before this implementation increment can be accepted.
