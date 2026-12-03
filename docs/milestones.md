# Project Milestones and Release Readiness

## Current release status

**Phase:** Beta  
**Version:** `1.0.0-beta.1`  
**Stable release:** `1.0.0` is not yet released.

Ouroboros has entered Beta. The focus is now stabilization, regression prevention, physical application/runtime acceptance, remaining hardware evidence, recovery assurance and release documentation—not adding features merely to increase scope.

**Latest Beta exact-head validation (2026-12-01):** Physical CI #544 passed with **399 automated tests** on the consolidated Beta head. Manifest/safety validation, shell syntax, installer and deployment dry-runs passed; read-only host checks confirmed **43/43 base packages** and **16/16 applications** from approved sources. Application runtime and final hardware gates remain separate.

- **Accepted:** M0 installer foundation, M4 read-only Control Center, and M6 Wallpapers with owner-confirmed live readiness, visible second-wallpaper accent synchronization and automatic timed rotation.
- **In progress:** M1/M1.1 application runtime compatibility, M2 final hardware evidence, and M5 Settings/desktop customization and explicit update/recovery workflow.
- **Recovery boundary:** the M3 backup/recovery foundation has passed its defined tests; whole-system rollback, package rollback, service rollback and privileged apply paths are not claimed.

The 1.0.0 release gate requires the critical M0/M1/M1.1/M2 acceptance checks, documented recovery behavior, and no unresolved critical/high-severity defects. CI success alone does not close physical runtime or hardware checks.


### Beta implementation update — 2026-12-02

- The owner confirmed that REAPER successfully records audio on the physical workstation and accepted the recording runtime step as complete. Playback was not separately confirmed and is not claimed as an independent pass.
- Settings Audio is being upgraded from user-defined friendly aliases to QPWGraph-matched PipeWire endpoint names. Physical devices now have profile selectors and Enable/Disable switches using WirePlumber; Off selects profile 0, and each card's last active profile is remembered by stable device name.
- Backend and Settings regression tests cover QPWGraph label parsing, hardware grouping, profile parsing, Off/restore, stale device identity and unavailable profiles.
- Exact-head Physical CI #576 passed **407/407 tests** and all manifest/safety, package/source, shell, installer/deployment dry-run and read-only host acceptance stages. The audio profile UI remains owner-acceptance pending before stable release.


| Milestone | Scope | Exit evidence | Status |
|---|---|---|---|
| M0 | Installer foundation, safety policies, tests and physical-runner CI | Main-branch CI passes; physical desktop boots into Hyprland | Complete |
| M1 | Complete workstation applications | One fixed application set; all manifest entries included; no application-selection option; package provenance and installer preflight | Historical clean-install evidence passed on 2026-11-30 (40 base packages and 15 application records). The current 16-entry set (12 official native plus 4 Flathub) and 43-package base manifest passed the read-only physical-host check in Physical CI #470; application GUI/runtime acceptance remains in progress |
| M1.1 | Native-first application layer | Only official `core`/`extra`/`multilib` Pacman repositories; installed native targets not foreign; Flathub only from the official remote with verified installed origin; AUR forbidden; clean-install and application compatibility evidence | Historical 2026-11-30 clean-install result: 40/40 base packages, 11/11 native apps and 4/4 Flathub apps. Current Physical CI #470 confirmed 43/43 base packages and all 16 current application records (12 native, 4 Flathub) from approved sources; runtime compatibility remains open |
| M2 | Physical workstation hardware integration | AMD GPU/Vulkan/VA-API, display, audio playback/capture, network, keyboard, allowlisted volume and persistent WOL checks | In progress — user confirmed external Wake-on-LAN works on 2026-11-30; dedicated OpenGL renderer evidence and post-reinstall hardware revalidation remain. Earlier physical evidence records both AMD GPUs, RADV, VA-API, QHD/155 Hz, H510-PRO playback/capture and network |
| M3 | Backup, recovery, rollback and diagnostics | Verified backup, restore drill, failed-config-update rollback, project-update journal, and redacted diagnostics | Defined Alpha.59 scope passed: Physical CI #190 (156 tests) and consolidated read-only live-desktop acceptance; whole-system rollback and privileged apply paths remain unclaimed |
| M4 | Control Center and System Manager | Read-only GUI, responsive layout, keyboard navigation, system-adaptive appearance and recovery visibility | Alpha.68 integrated and visually accepted; Physical CI #295 passed (221 tests), portal dependency regression passed in #296; no privileged UI actions are in scope |
| M5 | Settings app and complete desktop customization | Global appearance; Waybar themes/layouts/icons/fonts; modular Hyprland configuration; audio; SwayNC theme synchronization; project/OS/Flathub updates; compatibility and safe-apply evidence | Alpha.109.5 adds a four-style neutral Waybar surface gallery with schema-7 migration and preserves wallpaper-only accents; Alpha.109.3 adds Hyprshot to the required official application set, integrates monitor/window/region screenshot shortcuts, removes hardcoded chromatic starter accents, and labels the three desktop apps Settings, Wallpapers and Control Center. Exact-head Physical CI #470 passed 372 tests; the host check confirmed 43 base packages and 16 applications from approved sources. Settings relaunch, full theme gallery, optional audio meters/mute, advanced Hyprland monitor/input/keybindings, SwayNC live acceptance and explicit update apply/recovery remain open |
| M6 | Local-folder Wallpapers app and wallpaper-driven desktop palette | User-selected folder, configurable rotation, pause/next/previous, no search/discovery, deterministic palette extraction and synchronized project-owned themes | **PASS — owner-confirmed 2026-12-01.** Live readiness checks passed with 26 image files and all configured consumer interfaces ready; a second wallpaper visibly propagated its derived accent across Waybar, GTK, Fuzzel, SwayNC, Hyprland and Kitty without changing Light/Dark mode; automatic timed rotation and wallpaper-derived accents were confirmed to update together. The exact configured interval and observed cycle count were not recorded; the normal target remains 15 minutes. Qt 5/6 and XDG Desktop Portal reported interface/configuration readiness, not separate visual acceptance. No search/discovery/acquisition is in scope, and no manual accent override is allowed |

## M5 — Settings and desktop customization

The product direction is one central Settings application. There is no standalone Customization app. Settings is intended to manage global appearance, Waybar themes/layouts/icons/fonts, modular Hyprland configuration, audio, notification styling and updates. The Settings scope and acceptance plan are in [M5 — Settings and Desktop Customization](m5-visual-customization.md).

Alpha.74 contains the initial appearance/audio foundation. Alpha.75 adds a persistent six-section Settings sidebar. Alpha.83 implemented the Waybar Studio core; Alpha.84 extends it with left/center/right placement for workspaces, clock, CPU, memory, audio and tray, optional hiding for CPU/memory/tray, curated clock formats, duplicate-managed-module rejection and schema-1 preference migration. The controller persists preferences and atomically publishes validated config and light/dark styles with backups/rollback, while reloading Waybar without restarting audio. Exact-head Alpha.83 Physical CI #393 passed 280 tests and the 43-package host check. Alpha.84 needs its own exact-head CI and live GUI acceptance. Drag-reorder, additional presets, modular Hyprland Studio, SwayNC synchronization, optional audio meter/mute controls and Updates remain planned.

The separate Wallpaper application is M6. It must let the user choose local folders and rotate only those images on a configurable interval. There is no internet search, discovery engine or automatic acquisition. Each wallpaper change will generate a constrained palette to coordinate accents across supported desktop components while preserving the user's System/Light/Dark mode.

## Alpha.105 — Waybar custom ordering

Waybar Studio now stores a deterministic sequence for all six managed modules. The order editor moves a selected module one step earlier or later only within its current visible group. It does not reorder unmanaged custom modules, and it rejects hidden/unknown modules and invalid sequences. The four existing order profiles remain available and load their corresponding sequence.

- Preference schema 5 migrates schema 1–4 while preserving the previously selected order profile.
- The in-app preview uses the exact saved/pending sequence.
- Apply still publishes config, styles and private preference state transactionally with dated backups and rollback.
- Exact-head Physical CI is pending.

## Alpha.70 — physical desktop package baseline

The fixed official-Arch base manifest now includes five additional packages confirmed on the physical workstation: `hyprlock`, `swaync`, `awww`, `alsa-utils` and `libva-utils`. Regression tests require all five in the base manifest and explicitly prohibit `hypridle`, preserving the no-automatic-screen-off and no-inactivity-lock policy. The plan-only base installer must list every addition. Physical runner CI validates repository availability/preflight and runs the read-only live-host M1 source/package acceptance. That checks the current workstation only and does not replace a clean-install rehearsal. The owner has made the same physical workstation available for a controlled OS reinstall; see [the clean-reinstall rehearsal](qa/clean-reinstall-rehearsal.md) for disk, data and runner safeguards.

The initial physical evidence and updated M2 record are linked from the README. The new clean-install package/source pass is recorded in [fresh physical clean-install acceptance](qa/clean-install-package-acceptance-2026-11-30.md). VA-API capability evidence is recorded; the user has confirmed Wake-on-LAN is working. A dedicated OpenGL renderer report and post-reinstall hardware revalidation remain outstanding. Application runtime checks are not yet complete.

## Alpha.69 — strict post-install acceptance

A new read-only post-install checker, `scripts/ci/host_m1_complete_acceptance.py`, verifies that all declared base packages and all 15 workstation applications are installed from the approved sources: 11 official native packages and 4 system-wide Flathub applications. Automated tests cover missing applications, manifest-count drift and source-distribution drift.

This is deliberately separate from the existing live-host source preflight. It is not run by normal Physical CI because the self-hosted runner is the working desktop and does not yet represent a freshly installed workstation. The read-only clean-install package/source checker passed on the newly installed physical Arch system on 2026-11-30. M1/M1.1 remain open only for the application-by-application runtime checklist in `docs/qa/m1-complete-install-acceptance.md` and remaining integration evidence. The existing self-hosted runner was retired by reinstall and must be re-enrolled under the hardened security boundary.

## M1.1 — Native-first application layer

This is a major project priority and a strict project rule:

1. Prefer native application packages from the official Arch Linux repositories.
2. Use Flatpak from Flathub only when no suitable official native package is available.
3. Never use the AUR: no AUR helpers, PKGBUILDs, `makepkg`-based AUR builds or third-party native repositories.
4. Native application packages are installed directly with pacman; no package helper is permitted.
5. Flatpak itself is installed from the official Arch repositories only when a selected fallback requires it.
6. Use one fixed Flathub remote and explicit app IDs/branches.
7. No sandbox permissions are broadened automatically. Every required permission must be justified and tested.

The application manifest contains one fixed complete-workstation set that references every declared application. There are no alternate profiles, optional application groups or profile-selection arguments. All 16 applications are always selected. The manifest permits only `official` and `flatpak` sources. Unknown sources, including `aur`, are rejected. If an official package is unavailable and no Flathub fallback is declared, preflight blocks rather than searching for an AUR package.

Acceptance requires deterministic manifest validation, clean-install bootstrap, official package availability checks, app/branch verification, update behavior, explicit user approval, reproducible CI coverage and physical testing of audio, GPU, gamepad, external library and desktop integration. Green unit-test and preflight runs validate automation, not complete application compatibility.

## Project boundary

This is a physical-workstation project. Virtual machines, nested compositors and VM-based acceptance tests are out of scope. CI runs non-destructive checks on the dedicated, restricted self-hosted runner; physical hardware acceptance is performed on the actual workstation with read-only checks wherever possible.

## Release policy

- `0.x.y` is pre-1.0 and must remain non-destructive by default.
- `1.0.0` requires critical M0/M1/M1.1/M2 acceptance tests, documented recovery and no unresolved critical/high-severity defects.
- A green static CI is not a working-desktop claim. End-to-end and physical-hardware claims require recorded evidence.
- A failed required test blocks a stable release. A waiver must be explicit, scoped, dated and documented; it cannot waive data-loss protections.

## M2 — Physical hardware acceptance

The current physical evidence is recorded in [M2 hardware acceptance](qa/m2-hardware-acceptance.md). Audio playback and microphone capture have both been confirmed by the user. The user has also confirmed that Wake-on-LAN works. A dedicated OpenGL renderer report and post-reinstall hardware revalidation remain outstanding.

## M3 — Backup and recovery foundation

The first implementation and its safety boundaries are documented in [M3 backup and recovery](maintenance/m3-backup-recovery.md). The initial tool snapshots only the project-managed Hyprland Lua configuration, verifies SHA-256, and keeps restore plan-only unless `--apply` is supplied. This is a foundation, not completion of M3.

### M3 recovery hardening — alpha.16

Restore now validates restrictive configuration permissions and fsyncs the containing directory after atomic replacement. Unsafe source permissions and tampered manifest modes are covered by tests. This remains an incremental reliability improvement; M3 recovery drills and transaction rollback are still outstanding.

### M3 recovery drills — alpha.17

Alpha.17 adds isolated adversarial drills for malformed/tampered and duplicate
manifests, missing/corrupt payloads, traversal, symlinks and special files, interrupted
atomic writes, failed-restore rollback, a simulated failed configuration-update
rollback and best-effort diagnostics redaction. Acceptance remains blocked until the
complete suite and physical-workstation validation pass, the final diff and exact PR
head are reviewed, and all evidence is recorded. M3 remains open; these tests do not
establish whole-system or power-loss recovery.


### M3 snapshot durability — alpha.18

Snapshot creation flushes payload and manifest data, syncs staged directory entries
before publication, and syncs the backup-root directory after atomic publication.
Regression tests cover pre-publication fsync failure cleanup and post-publication
directory-sync failure reporting. This improves snapshot durability semantics but
does not constitute a power-loss guarantee or complete M3 acceptance.


### M3 alpha.19 regression correction

Fix snapshot manifest newline serialization and assert fsync calls using the temporary staging paths that are atomically renamed at publication. Alpha.18 failed physical validation; alpha.19 awaits a fresh complete run.



### M3 alpha.20 recovery-drill correction

The alpha.19 physical run reduced the reported failures to one error in the
directory-sync rollback drill: its broad `os.fsync` mock interrupted the
pre-restore safety snapshot rather than the restore commit. The test now targets
the destination directory by descriptor identity and allows rollback syncing to
complete. Alpha.20 requires a fresh full physical validation; M3 remains open.


### M3 diagnostics redaction expansion — alpha.21

Expanded the best-effort diagnostics text redactor to cover common credential labels, Authorization bearer/basic values, common GitHub/OpenAI-style and AWS token prefixes, URL user/password credentials, and PEM/OpenSSH private-key blocks. Added regression coverage and documented limitations. This does not replace allowlisted collection or manual review; it does not guarantee arbitrary secrets are removed. Alpha.21 requires a fresh physical test run.


### M3 config deployment transaction — alpha.22

The unified installer now uses a controlled transaction wrapper for the allowlisted Hyprland Lua deployment. It records prepared/committed/rolled-back/rollback-failed states, snapshots the pre-existing config, restores it after a failed deployment, and safely removes only the exact repository config after a failed first deployment. Scope is explicitly limited to this config file; package/system rollback is not implemented. Temporary-home tests cover the transaction paths. Alpha.22 requires full physical validation.


### Alpha.22 validation regression and alpha.23 correction

The physical alpha.22 validation failed: `redact-diagnostics.py` had an unterminated string literal in the credential-field regex, preventing the diagnostics test module from importing. The transaction tests and other displayed tests ran, but the full suite failed and alpha.22 is not accepted. Alpha.23 corrects the regex using a triple-quoted raw pattern. A fresh full physical test run is required; no pass is claimed yet.


### Alpha.23 physical validation — passed

Fresh shallow clone of `m3/recovery-drills-alpha.17` on the user's physical Arch workstation. Manifest validation passed (33 unique base packages; application profiles, TOML and safety defaults valid). Full unit suite: **67 tests passed**, zero failures/errors. Shell syntax checks passed. Final validation exit code: **0**. This validates the exact alpha.23 branch head after the alpha.22 diagnostics-regex syntax failure was corrected. It does not establish whole-system rollback or complete M3 acceptance.


### M3 package inventory metadata — alpha.24

Added read-only Pacman package inventory capture before the unified installer makes its first system change. It records installed package names and versions, explicit/dependency reason, architecture and foreign-to-sync-database status, with atomic mode-0600 output under the user's local data directory. It does not imply AUR provenance or provide package rollback. Tests cover parsing, command failures, permissions, symlink safety and installer ordering. Alpha.24 requires fresh physical validation.


### Alpha.24 physical validation — passed

Fresh shallow clone of the exact alpha.24 branch head tested on the user's physical Arch workstation. Manifest validation passed (33 unique base packages); **75 unit tests passed** with zero failures/errors; shell syntax checks passed; final validation exit code: **0**. The seven package-inventory tests passed, including read-only query verification, explicit-package parsing, inconsistent-result rejection, Pacman failure handling, atomic mode-0600 output, symlink refusal and installer ordering. This validates alpha.24's tested behavior, not package rollback or whole-system recovery.


### M3 allowlisted diagnostics collector — alpha.25

Added `make diagnostics` backed by a fixed allowlist: selected OS-release fields, kernel version, installed package list and failed system-service summary. Commands run without a shell, with a fixed minimal environment, bounded timeout and output, and best-effort redaction. The collector refuses root, does not inspect user files, environment variables, disks, mounts, `/mnt/storage`, browser data or private keys, and does not save or transmit the report. Output requires user review before sharing. Legacy host inventory scripts remain separate and are not the safe-to-share diagnostics interface. Unit tests cover command allowlisting and privacy boundaries. Alpha.25 requires fresh physical validation.


### Alpha.25 physical validation — passed

Fresh shallow clone of the exact alpha.25 branch head tested on the user's physical Arch workstation. Manifest validation passed (33 unique base packages); **81 unit tests passed**, zero failures/errors; shell syntax checks passed; final validation exit code: **0**. This includes the new allowlisted diagnostics collector tests. No installer/recovery apply operation or live desktop change was performed. M3 remains open; the result does not establish whole-system rollback or complete recovery acceptance.


### M3 private snapshot artifacts — alpha.26

Recovery backup artifacts are now stored with owner-only permissions: backup root and snapshot directories mode 0700; copied payload and manifest files mode 0600. Restore still uses the original validated source mode recorded in the manifest. A regression test uses a mode-0644 synthetic source and verifies the private backup boundary.

### Alpha.26 physical validation — passed

Fresh shallow clone of the exact alpha.26 branch head tested on the user's physical Arch workstation. Manifest validation passed (33 unique base packages); **82 unit tests passed**, zero failures/errors; shell syntax checks passed; final validation exit code: **0**. The new snapshot privacy regression passed, confirming owner-only backup directories and private payload/manifest files even when the synthetic source is mode 0644. No installer/recovery apply operation or live desktop change was performed. M3 remains open; this does not establish whole-system rollback or a power-loss guarantee.


### M3 read-only host acceptance — alpha.57

Alpha.57 adds a read-only real-host acceptance script for the fixed diagnostics
collector and Pacman inventory. Diagnostics stay in memory and are never
uploaded or saved. The inventory is retained locally with a mode-0700 directory
and mode-0600 file; schema, package rows and counts are verified without
printing package metadata. Only read-only Pacman queries are invoked. No package,
service, mount or configuration changes are performed, and the protected
storage location is not accessed. Automated validation passed (132/132 tests); real-host read-only acceptance passed on the Arch workstation. M3 remains open.


### M3 project-update transaction journal — Alpha.58

Alpha.58 introduces a durable, owner-private project-update journal covering preflight,
pre-change package inventory, sudo authorization, base system upgrade, application
installation, Wake-on-LAN, allowlisted mount configuration, core services, and the
final Hyprland config deployment. Each phase is durably marked before and after
execution; interrupted and failed runs remain inspectable through a read-only status
command. The config deployment is moved to the final stage and continues to use its
dedicated snapshot/rollback transaction. Package, Flatpak, service and mount changes
are explicitly not represented as automatically reversible. Automated validation passed (144/144 tests), manifest validation passed (33 unique base packages), and shell syntax checks passed. Read-only real-host status acceptance passed: `project-update-transaction.py --status` reported no existing journal and made no changes. The full installer `--apply` workflow remains untested; M3 remains open.


### M3 serialization and consolidated desktop acceptance — Alpha.59

Alpha.59 adds an owner-private advisory lock to prevent overlapping project updates.
A process-termination integration drill exits abruptly during a simulated base
upgrade, then verifies that the durable phase journal remains inspectable and the
kernel lock is released. A failed final config-deployment stage is recorded as a
partial failure; its config-specific rollback remains the responsibility of the
existing tested config transaction. Package, Flatpak, service and mount changes are
not represented as automatically reversible.

The consolidated `scripts/ci/host_m3_acceptance.py` runs the remaining desktop-side
checks in one pass after runner validation. It reuses the retained private snapshot
and inventory, validates diagnostics and Pacman output in memory, exercises
snapshot verification and restore plan-only, checks project-update status/dry-run,
and checks config-deployment dry-run. It verifies that local M3 artifacts and the
active Hyprland config remain unchanged. It does not run any `--apply` operation.

Physical CI run 186 passed: **156/156 tests**, manifest validation (33 unique base
packages), native-audio preflight, shell syntax, project-update CLI smoke tests,
and installer component dry-runs. The final consolidated live-desktop acceptance
is prepared for the owner-operated final gate.

## M1 / M1.1 — Alpha.60 provenance and dry-run hardening

The base installer now validates the configured Pacman repository set before
its first system-upgrade transaction, rejecting repositories outside
`core`, `extra` and `multilib`. Every base manifest package is checked
against the enabled official sync databases, and a manifest target that is
listed as foreign by Pacman blocks the operation. These are source-policy
checks, not cryptographic proof of a package's original installation history.

Application preflight validates each declared native package against its
specified official repository even when the package is already installed. It
rejects foreign native targets and non-approved Pacman repositories. When
Flatpak fallbacks are selected, it verifies the official Arch Flatpak package,
restricts the system-wide remote set to canonical Flathub, and checks that an
installed fallback reports Flathub as its origin. A clean-install path where
Flatpak is not installed yet is treated as a planned official package only
when `extra/flatpak` is available.

The unified installer dry-run no longer invokes the base package dry-run
through sudo. It runs as the normal desktop user and performs no package,
service, disk, mount, boot, or configuration change.

The initial Alpha.60 changes were superseded by the fixed-set Alpha.61
implementation and subsequent M1/M1.1 live source validation recorded above.
Those checks do not establish a repeatable clean installation or full
application compatibility.


### M1/M1.1 — one fixed workstation application set

The application manifest and all installer entry points now expose one complete set.
The fixed set includes every native and Flathub-fallback application in the
manifest; callers cannot select a subset. The M1.1 read-only live-host acceptance
passed on 2026-11-29: all 33 base packages were installed and non-foreign, all 11
native targets were available from their declared official repositories, and the
base, complete-application and unified-installer dry-runs remained plan-only.
Runtime compatibility and a clean-install rehearsal remain separate gates.


### Alpha.61 — fixed complete workstation application set

Alpha.61 removes application subset selection across the manifest, application
installer, unified installer, project-update transaction, live acceptance and CI.
The sole fixed set includes all 15 declared applications: 11 official native
package targets and four Flathub fallbacks. The CLI no longer accepts
`--profile`; the installer preview and apply paths both select the same complete
set. The current M1/M1.1 status is recorded in the milestone table: source
validation passed on the live host, while clean-install repeatability and
runtime application compatibility remain open.


## M4 — Control Center and System Manager (Alpha.62–68)

The Control Center is a native GTK4, read-only application with Overview,
Desktop, Hardware, System Manager and Recovery pages. The integrated Alpha.68
implementation includes a responsive card layout, independently scrolling
navigation, selected-page retention after refresh, Ctrl+1–5 page navigation,
Ctrl+R refresh, visible keyboard focus, relative typography and automatic
light/dark appearance following the desktop's GTK system color-scheme
preference. Optional application-local previews cover light mode and both
high-contrast combinations.

The normal UI has no privileged operations and does not mutate packages,
services, mounts, disks, boot, wallpapers or configuration.

### Live physical-workstation acceptance

The user confirmed:
- The application opens from the Hyprland application menu.
- All five pages, keyboard shortcuts and refresh work.
- Responsive cards and selected-page retention work.
- The light-blue focus indicator is visible and accepted.
- Light mode is accepted.
- Dark/high-contrast and light/high-contrast previews are both accepted.

### Physical CI evidence

- Alpha.64–68 individual and integrated validation passed.
- Clean-base Alpha.64–68 Physical CI #294 passed with 221 tests.
- Full M4 integration Physical CI #295 passed with 221 tests, manifest validation,
  the complete 15-application preflight, shell syntax, project-update journal,
  Control Center deployment dry-run and installer dry-runs.
- Physical CI #296 passed after a regression test was added for the three XDG
  portal packages required for Wayland system appearance integration.

The M4 implementation is integrated on the M4 branch. Its overarching PR remains
a draft stacked on the M1/M1.1 integration branch; this does not close the separate
M1 clean-install and application-compatibility gates or declare the complete
desktop installer release-ready.


## Alpha.106.1 — GTK application startup correction

The Settings GTK application now passes `sys.argv` to `Gtk.Application.run` instead of an empty argument list. A regression assertion guards the startup call. The failure mode under investigation was a clean immediate process exit without a window. Exact-head Physical CI and live GUI launch confirmation remain required.

## Alpha.106 — searchable Hyprland shortcut reference

The Settings / Hyprland Studio page now displays a searchable, read-only reference for the 29 shortcuts in the tracked Hyprland Lua profile. It covers application launch, close/float, directional focus and workspace actions. Modifier and application labels are sourced from the configuration. The parser recognizes only the supported profile structure and rejects symlinked or malformed configuration. Search is case-insensitive across shortcut, action and category.

The parser is included in the user-local Settings bundle. Regression tests cover the complete shortcut count, workspace 10 key mapping, dynamic modifier/application labels, search, invalid bindings, unsupported modifiers, changed workspace loop and symlink refusal. No keyboard hook, key capture, configuration write, command execution or compositor reload is added. Safe keybinding editing remains future work. Alpha.106 exact-head Physical CI #46722492803 passed. Owner-operated visual acceptance remains required.


## Alpha.107 — expanded Waybar and Waybar-anchored audio selection

The panel grows from six managed modules to 16: application launcher, Hyprland workspaces, active-window title, MPRIS, CPU, memory, temperature, root-disk usage, network throughput, Bluetooth, audio devices, SwayNC notifications/DND, keyboard layout, idle inhibitor and tray. Settings exposes per-module visibility/left-center-right placement, four layout/order presets, and a custom sequence editor. Preference schema 6 migrates existing saved schemas 1–5 and retains user-defined modules during config merging. The disk widget targets only `/`; no battery/backlight is enabled for the desktop and no idle-lock/screen-off service is introduced.

The audio indicator displays current playback and microphone defaults. Clicking it opens a one-stage Fuzzel dropdown anchored to the current Waybar edge. The combined list distinguishes `OUTPUT` and `MIC` choices and marks current defaults. Choosing a row revalidates the current device list and changes only the selected default via WirePlumber; no audio service is restarted and existing streams are not moved.

Alpha.107 requires exact-head Physical CI, followed by live GUI review of panel density, module visibility/order, network/temperature reporting and the anchored audio selector on the active Wayland session.


## Alpha.107.1 — compatibility and audio-popup path correction

The first Alpha.107 CI run exposed six automated-test regressions. The follow-up restores the existing 10 px default module padding, retains the prior clock/audio wallpaper CSS selector while extending accent styling to new indicators, aligns the Fuzzel label-spacing test with its numeric identifier separator, and rejects non-user-owned/symlinked paths when positioning the Waybar-anchored popup. A fresh exact-head Physical CI run is required.


## Alpha.107.2 — audio popup import correction

The Alpha.107.1 run exposed a missing standard-library `os` import in the safe Waybar popup-position helper. The import is added without changing popup behavior or its user-path/symlink protections. Fresh exact-head Physical CI is required.


### Alpha.107.2 physical CI — passed

Exact-head Physical CI run #46729995104 passed on the self-hosted Arch workstation. **351 unit tests passed**. Manifest and safety validation, complete application source preflight, shell syntax, project-update journal CLI checks, Control Center deployment dry-run, installer dry-runs, read-only physical host package/source baseline and wallpaper session-readiness check all passed. This validates automation and the host baseline, not interactive Waybar rendering or actual audio-menu selection; those remain owner-operated Wayland acceptance checks.


## Alpha.109 — Hyprshot screenshot integration

Hyprshot is now part of the one required workstation application set as official `extra/hyprshot` (12 official native applications plus the existing four Flathub fallbacks). The tracked Hyprland profile binds **Print Screen** to the active monitor, **Super + Print Screen** to the active window, and **Super + Shift + Print Screen** to an interactively selected region. The Settings shortcut reference validates and displays all 32 shipped shortcuts. Grim remains an automatic Hyprshot runtime dependency; it is not installed as a separate user-facing application. Package/source preflight, full automated tests and exact-head Physical CI are required before this milestone is accepted.


## Alpha.109.1 — Settings startup resilience and strictly wallpaper-derived accents

Settings now treats GSettings/portal appearance lookup as optional during startup and defaults to the user's System preference when lookup fails. Exceptions during GTK page construction produce a selectable diagnostic window; failures before the window exists are written privately to `$XDG_STATE_HOME/arch-hyprland-desktop/settings-startup.log` (or the standard user state directory) and sent through `notify-send` when available. The Waybar and Hyprland Settings previews consume the active wallpaper palette, not a hardcoded accent. Notifications no longer generates a purple/blue palette when no wallpaper is active; it uses an explicitly marked neutral grayscale fallback. No manual accent override or screenshot-color lock is permitted. The owner subsequently confirmed a second wallpaper's derived accent visibly synchronized across Waybar, GTK, Fuzzel, SwayNC, Hyprland and Kitty without changing Light/Dark mode, and confirmed that automatic timed rotation updates the derived accents together with the images. The exact configured rotation interval and observed cycle count were not recorded.


## Alpha.109.2 — neutral Qt and Fuzzel starter palettes

The source Qt 5/6 color schemes and Fuzzel Light/Dark themes previously contained fixed blue/purple accents. Their RGB channels are now grayscale in the shipped templates. When an active wallpaper palette is available, the appearance bridge replaces the documented Qt accent roles and Fuzzel color fields with tokens extracted from that image. This prevents first-launch or pre-sync surfaces from showing a preset hue and preserves the strict rule: the active wallpaper is the only source of chromatic accent colors. New regression tests parse the Qt/Fuzzel starter files and verify their colors are neutral.


## Alpha.109.3 — concise desktop application names

The desktop menu labels and visible window headings are now **Settings**, **Wallpapers** and **Control Center**. Previous branded names and the wallpaper-studio label are removed from user-facing desktop UI. Existing application IDs, desktop-entry filenames, install directories, settings/state paths and service identifiers remain unchanged, preserving existing launchers and saved preferences. Regression tests assert the concise menu names and live window headings.

Exact-head Physical CI run **#470 passed on 2026-12-01 with 372 tests**. The read-only host acceptance confirmed 43/43 declared base packages, 12/12 official native application packages and 4/4 Flathub fallbacks. The isolated CI wallpaper probe correctly could not inspect the interactive user's Wayland session; owner-operated live-session, second-wallpaper visual and timed-rotation acceptance were subsequently confirmed on 2026-12-01 (see the M6 milestone record and [interactive acceptance runbook](qa/m5-m6-desktop-acceptance.md)).


## Alpha.109.5 — neutral Waybar surface-style gallery

Settings now offers four previewable Waybar surface treatments: Capsule (the unchanged default), Minimal, Flat and Translucent. The styles change only surface opacity, border and corner treatment; no preset hue is added. The active wallpaper remains the sole source of chromatic accent tokens. Saved Waybar preferences advance to schema 7, with safe migration from schemas 1–6. The feature has focused validation for style enum boundaries, light/dark rendering, no prohibited or preset colors, migration and Settings UI wiring. Exact-head Physical CI is required before acceptance; live appearance still needs a visual review on the interactive desktop.

## Alpha.109.4 — installation and acceptance documentation alignment

The clean-install example and operator runbook now point to the current M5/M6 integration branch rather than the superseded M4 branch. Current acceptance criteria use the 16-entry fixed application manifest (12 official native packages and 4 Flathub fallbacks). The 2026-11-30 clean-install transcript remains historical evidence for the 15-entry set at that time; it is not retroactively relabeled as a 16-entry clean install. The README, version file and milestone status now describe the same tested integration state.

## Final 1.0.0 owner acceptance — 2026-12-03

**Release decision:** the owner has declared the Ouroboros project complete and accepted the 1.0 feature set. The owner-operated checks below supersede older historical status notes in this document that still describe these same checks as pending.

| Area | Final owner result |
|---|---|
| M1 — workstation applications | PASS — all installed applications confirmed working; Hyprshot capture/save, REAPER record/playback and Spotify playback explicitly confirmed |
| M2 — physical hardware | PASS — OpenGL on RX 6750 XT, AV1 hardware encode/decode, post-reinstall hardware revalidation and full reboot/startup confirmed |
| M3 — backup/recovery | PASS within documented scope — test configuration backup and restore confirmed; not a whole-system rollback guarantee |
| M5 — Settings/customization | PASS — Waybar seven themes and module editor, Hyprland Studio, keybindings, audio controls/profiles, appearance, notifications, network, SDDM, Updates and keyboard input confirmed |
| M6 — wallpapers | PASS — owner previously confirmed manual and timed rotation with wallpaper-derived accent synchronization |
| Startup | PASS — full reboot confirmed SDDM, Hyprland, Waybar, wallpaper rotation and audio working |

The exact-head Physical CI run **#47038635166** passed on commit `5845a3f1bbe4b586c234045ec60995f777ff9ebd` with all workflow stages successful. The owner-operated acceptance above is separate evidence and is not inferred from CI.

**Release scope and limitations:** Ouroboros 1.0.0 is the completed release of the documented Arch Linux + Hyprland workstation project. Recovery remains limited to the explicitly documented configuration scope; it does not promise whole-system/package/service rollback. The wallpaper rotation target remains 15 minutes; the exact observed interval and cycle count were not recorded. No future feature work is implied by this completion record.


### Unified 1.0 installer closure — 2026-12-03

The single `install.sh` entry point is the complete clean-install orchestrator. Before asking for confirmation or applying changes, it checks all installer source assets and runs non-mutating dry-runs for base packages, all fixed applications, Hyprland, Control Center, Settings/Wallpapers, SDDM, Wake-on-LAN, core services and allowlisted mounts. The normal apply path then deploys the same components; no separate Settings, keybinding, application, wallpaper, Control Center or SDDM installation command is required.

The base package manifest now explicitly includes `acl`, required for the SDDM wallpaper snapshot ACL setup. A regression test protects this dependency. A second test protects the full-bundle preflight contract, and the Power Menu desktop launcher is generated with valid desktop-entry line breaks.
