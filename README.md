# Arch Hyprland Desktop

A reliability-first, reproducible Arch Linux + Hyprland desktop. **GitHub is the source of truth.**

> **Status:** `0.1.0-alpha.63` — M0 is established. M1/M1.1 now has one fixed complete-workstation application set: all 15 declared applications are selected automatically, with no profile selector or optional application groups. Alpha.63 disables core-testing, extra-testing and multilib-testing before package transactions, preserving stable core, extra and multilib, rejects foreign native targets, validates exact repository availability, installs Flatpak as a required base package, restricts Flatpak to the official Flathub remote and verifies installed fallback origins. Physical CI #202 passed 175 tests; the read-only live M1 host acceptance also passed on 2026-11-29 (33/33 base packages, 11/11 native targets available, plan-only installer flows). Alpha.63 automated and physical-runner validation passed on the self-hosted Arch runner (184 tests; stable-only application preflight; shell syntax; project-journal exercise; installer dry-runs); the Alpha.61 single-set changes also require a fresh validation run; only Firefox is currently installed from the application manifest and Flatpak is not installed, so application runtime compatibility and clean-install repeatability remain open. M2 physical evidence confirms GPU/Vulkan, display, keyboard, network, allowlisted volume mounting, headset playback and microphone capture; external magic-packet wake validation remains open. M3's defined backup, recovery, diagnostics, private inventory and project-journal scope passed Physical CI #190 and consolidated read-only live-desktop acceptance on the Alpha.59 development line. Whole-system rollback and privileged apply paths are not claimed. This alpha is not a production release.

## Package delivery policy

**Priority 1 — native official Arch packages. Priority 2 — Flatpak from Flathub. AUR is never permitted.**

For every application, the installer prefers a package in the official Arch repositories. Flatpak is installed as part of the base workstation. Flathub is used only for the four explicitly declared fallback applications. It never falls back to the AUR. No AUR helper, PKGBUILD, build-from-AUR workflow or third-party native repository is allowed.

Stable Firefox is installed natively as `firefox`. Native packages are pinned to official Arch repositories: Firefox, EasyEffects, qpwgraph, Guitarix, Calf plugins, Steam, Prism Launcher, Spotify (via the official `spotify-launcher`) and REAPER. RPCS3, Discord, Whatsie and Heroic currently use Flathub as fallback applications. The manifest is explicit: `source = "official"` or `source = "flatpak"`; any other source, including `aur`, is rejected.

Native application packages are installed with repository-qualified `pacman` targets from explicitly allowed official repositories (`core`, `extra`, `multilib`); third-party repositories cannot supply these packages. The single fixed workstation set includes Steam plus `lib32-mesa` and `lib32-vulkan-radeon` for AMD 32-bit graphics. The installer automatically disables active [core-testing], [extra-testing], and [multilib-testing] sections in /etc/pacman.conf before package transactions. It preserves stable [core], [extra], and [multilib] configuration, creates an exact one-time backup at /etc/pacman.conf.arch-hyprland-desktop.bak, and verifies the resulting repository list. The operation is idempotent and fails closed if verification fails. Testing repositories are not approved package sources. The root bootstrap uses a temporary sanitized Pacman config for prerequisite installation; the persistent config rewrite happens only after the installer displays its plan and the user explicitly confirms `--apply`. Physical CI uses a separate temporary stable-only config and never changes the runner's live Pacman configuration. The base audio stack includes official `pipewire-jack` for native Guitarix/REAPER integration. Flatpak itself is installed from official Arch Extra for the declared fallback applications. The installer prepares and verifies all Flathub fallbacks before starting native application installation. Flathub is the sole Flatpak remote. App IDs and optional branches are fixed in the manifest; arbitrary remotes, IDs, URLs and install scripts are rejected. The project does not silently widen sandbox permissions.

## Quick installation

On a clean Arch installation, log in as root and paste this single command:

```bash
pacman -S --needed curl && bash <(curl -fsSL https://raw.githubusercontent.com/sunxsaturn/arch-hyprland-desktop/m1/stable-pacman-repositories-alpha63/bootstrap.sh)
```

The bootstrap installs Git and Python, clones this branch into the normal desktop user's home directory, fixes ownership, and starts the installer as that user (never as root). It expects the account `sunxsaturn` to have been created during Arch installation and its `sudo` access to be configured. It does not overwrite an existing project directory. The installer still asks for confirmation before applying system changes.

The installer has exactly one fixed application set. It installs every application in the manifest on every normal installation; there are no smaller profiles, optional application groups or `--profile` selector.

## Complete workstation application set

The fixed set includes all of the following:

| Application | Delivery |
|---|---|
| Firefox stable | Official Arch: `firefox` |
| EasyEffects, qpwgraph, Guitarix, Calf plugins | Official Arch |
| Steam and AMD 32-bit Mesa/RADV support | Official Arch `multilib` |
| Prism Launcher | Official Arch |
| REAPER and Spotify launcher | Official Arch |
| RPCS3, Heroic Games Launcher, Discord, Whatsie | Flathub fallback |

Native official packages are preflighted and installed first. The installer then installs Flatpak from official Arch Extra as needed, configures the one approved Flathub remote, validates all four fallback references, and installs the fallbacks. AUR is never used.

### Source mapping

| Application | Preferred package/source |
|---|---|
| Firefox stable | Official Arch: `firefox` |
| EasyEffects | Official Arch: `easyeffects` |
| qpwgraph | Official Arch: `qpwgraph` |
| Guitarix | Official Arch: `guitarix` |
| Calf plugins | Official Arch: `calf` |
| Steam | Official Arch: `steam` (requires multilib) |
| RPCS3 | Flathub fallback: `net.rpcs3.RPCS3` |
| Prism Launcher | Official Arch: `prismlauncher` |
| REAPER | Official Arch: `reaper` |
| Heroic Games Launcher | Flathub fallback: `com.heroicgameslauncher.hgl` |
| Discord | Flathub fallback: `com.discordapp.Discord` |
| Spotify | Official Arch: `spotify-launcher` |
| Whatsie | Flathub fallback: `com.ktechpit.whatsie` |



## Backup and recovery (initial M3 foundation)

The maintenance tool snapshots only the project-managed Hyprland Lua configuration, stores snapshots under `~/.local/share/arch-hyprland-desktop/backups`, and verifies SHA-256 checksums. It never runs with `sudo`. Restore is plan-only by default; `--apply` is required to write the allowlisted file. See [M3 backup and recovery](docs/maintenance/m3-backup-recovery.md) and [M2 hardware acceptance](docs/qa/m2-hardware-acceptance.md). This initial tool is not a whole-system backup and does not back up packages, secrets, application data, system configuration or external volumes.

### Recovery validation (alpha.17)

Alpha.17 adds adversarial manifest/payload tests, failed-restore rollback coverage and
a best-effort diagnostics redactor. See
[the recovery drill matrix](docs/maintenance/m3-backup-recovery.md). These additions
do not declare M3 complete.


## Local diagnostics

Run `make diagnostics` to print a small, allowlisted, best-effort-redacted report for troubleshooting. It is not saved or uploaded automatically. Review the output before sharing. See [M3 backup, recovery and diagnostics](docs/maintenance/m3-backup-recovery.md) for the collection limits.


Alpha.27 additionally rechecks snapshot payload identity and integrity at the moment of restore/rollback copying, rejecting a final-component symlink swap after initial verification. This is a bounded race-hardening step, not a complete defense against all concurrent filesystem mutation.


Alpha.28 corrects the race-hardening regression test to assert the public restore failure contract and separately inspect the chained safety cause. The first alpha.27 physical run exposed an assertion mismatch: restore correctly wrapped the lower-level payload rejection in its documented `original configuration preserved` error, while the test expected the inner message at the top level.

Alpha.29 fixes the regression's expected newline literal; alpha.28 physical validation exposed this test-only assertion typo after the restore safety behavior and chained error checks passed.


Alpha.30 hardens snapshot-manifest loading: the manifest is opened with no-follow semantics, validated as a regular file through the opened descriptor, and parsed from that pinned descriptor. A regression swaps the manifest for a symlink between the initial verification phase and open; the open must reject it. This narrows a manifest final-component race and does not claim protection against every concurrent parent-directory mutation. Physical validation passed: 84 tests, manifest validation and shell syntax checks; exit 0.


Alpha.31 bounds snapshot-manifest reads to 1 MiB. The reader requests at most one byte beyond the limit and rejects oversized manifests before JSON parsing, preventing unbounded manifest allocation. A regression test verifies oversized input is rejected. Physical validation passed: 85 tests, manifest validation and shell syntax checks; exit 0.


Alpha.32's physical run exposed a regression-fixture issue: 2,000 levels of nesting are accepted by the platform JSON decoder and rejected later by schema validation, so the test did not exercise the `RecursionError` handler. Alpha.33 increases nesting to 12,000 levels while remaining below the 1 MiB byte limit; physical validation is pending.


Alpha.33's physical run showed that even 12,000 nested arrays were accepted by that machine's JSON decoder and then rejected by schema validation; the recursion-handler assertion therefore remained unexercised. Alpha.33 is recorded as failed overall. Alpha.34 replaces the runtime-dependent nesting assumption with a deterministic injected `RecursionError` at the JSON decoder boundary and verifies the CLI returns the controlled refusal without a traceback. Production handling is unchanged. Fresh physical validation passed: manifest validation (33 unique base packages), all 86 unit tests, and shell syntax checks; exit code 0.


Alpha.35 hardens snapshot creation against a final-component source-file replacement between initial path checks and copying. Source content is opened with no-follow semantics, checked as a regular file through the pinned descriptor, copied from that descriptor, and checked for metadata/size changes during the read. A regression swaps the allowlisted source for a symlink immediately before open and verifies that no snapshot is published. Fresh physical validation passed: manifest validation (33 unique base packages), all 87 unit tests, and shell syntax checks; exit code 0.


Alpha.36 extends snapshot-source race hardening to parent directories, but its first physical validation failed: two of 88 tests stopped at a capability check because the test hook wrapped `os.open`. Alpha.36 is not counted as passed. Alpha.37 captures the platform's descriptor-relative capability before test hooks can wrap the function; physical validation is pending.


**Alpha.37 — physically validated:** fresh shallow clone on the physical Arch workstation; manifest validation passed (33 unique base packages), all 88 unit tests passed including both source-race regressions, shell syntax checks passed, exit code 0. Alpha.36's failed run remains documented and is not counted as a pass. M3 remains open; PR #4 remains draft and unmerged pending further acceptance work.


**Alpha.38 — pending physical validation:** snapshot payload verification now opens each payload with no-follow semantics, validates the opened descriptor as a regular file, and hashes/counts bytes from that same pinned descriptor. A new regression replaces a payload with a symlink immediately before open and verifies rejection without reading the external target. Fresh physical validation passed: manifest validation (33 unique base packages), all 89 unit tests, and shell syntax checks; exit code 0.


**Alpha.38 physical validation — failed/incomplete:** the fresh Arch run passed manifest validation, but `test_snapshot_checksum_mismatch_is_rejected` failed because the diagnostic capitalization differed from the assertion. The subsequent FIFO payload test blocked in `open()` and the run was manually interrupted. The cleanup trap printed exit 0, but the test suite did not complete; this is not a successful validation. Alpha.39 adds nonblocking no-follow opens before descriptor type checks, aligns the checksum diagnostic, and bounds recovery-drill subprocesses to 10 seconds. Fresh physical validation is pending.


**Alpha.39 physical validation — failed:** manifest validation passed (33 unique base packages), but 4 of 89 tests failed. The FIFO no longer hung; instead, payload verification's broad error wrapper obscured the specific causes, causing checksum, missing-payload, FIFO-type, and truncated-payload diagnostic assertions to fail. The complete suite exited 2. Alpha.40 removes that broad wrapper so precise safety errors reach the CLI, treats either size or digest mismatch as a checksum mismatch, updates the symlink-race assertion to the precise refusal, and bounds backup subprocesses to 10 seconds. Fresh physical validation is pending.


**Alpha.40 — physically validated:** fresh shallow clone on the physical Arch workstation. Manifest validation passed (33 unique base packages); all 89 unit tests passed, including checksum mismatch, FIFO rejection without blocking, missing payload, truncated/corrupted payload, and payload symlink-swap regressions; shell syntax checks passed; final exit code 0. Alpha.38's incomplete run and alpha.39's 4/89 failure remain documented and are not counted as passes. M3 remains open; PR #4 remains draft and unmerged pending remaining acceptance work.


Alpha.41 hardens configuration deployment transactions: process-launch failures are
recorded as `not_started` without altering the existing configuration, and the
transaction-log directory is enforced as owner-only (0700). Regression coverage is
added; fresh physical validation passed on the Arch workstation: 33 unique base packages, 91/91 tests, shell syntax checks; exit 0. M3 remains open and PR #4 remains draft
and unmerged.


Alpha.42 closes a restore durability gap: staged restore and rollback files are fsynced again after chmod, before atomic publication. Isolated tests cover metadata-flush ordering, pre-replacement failure safety, and rollback-copy durability. Fresh physical validation passed on the physical Arch workstation: 33 unique base packages, 93/93 unit tests, shell syntax checks; exit 0. M3 remains open and PR #4 remains draft and unmerged.


**Alpha.42 — physically validated:** fresh shallow clone on the physical Arch workstation; manifest validation passed (33 unique base packages), all 93 unit tests passed, shell syntax checks passed, final exit code 0. The new post-chmod restore metadata fsync, failure-preservation, and rollback metadata durability regressions passed. M3 remains open; PR #4 remains draft and unmerged.


Alpha.43 adds a private, durable pending-restore journal around the allowlisted
configuration replacement. If a restore is interrupted, subsequent restores fail
closed until the recorded state is inspected. Seven isolated regression tests
cover publication ordering and interruption boundaries. Physical validation is
pending; PR #4 remains draft and unmerged.


Alpha.44 corrects two regression-test fault-injection assumptions exposed by physical validation: newline fixtures now match actual file contents, and rollback durability testing fails the initial destination-directory sync to exercise the rollback path before failing its sync as well. Fresh physical validation passed: 100/100 unit tests, manifest validation, shell syntax checks, exit code 0. The optional Discord Flathub fallback was unavailable and correctly reported as blocked; this did not fail validation.


Alpha.45 adds a read-only status command for interrupted restore journals. It validates the private journal and referenced snapshot, classifies the current allowlisted configuration against recorded hashes, and never attempts automatic recovery or changes files. Fresh physical validation is pending.


Alpha.45 physical validation ran 104 tests: 103 passed and one new status-classification test failed because its fixture made the original and intended snapshot identical. Alpha.46 separates those fixture states; fresh physical validation passed 104/104 tests and all manifest, safety, dry-run and shell checks on `arch-desktop-primary`. Alpha.47 adds read-only journal inspection tests for FIFO, oversized and non-private journal files; fresh physical validation is pending.


Alpha.49 pins current-configuration hashing during read-only restore status inspection and adds parent-directory/final-component symlink-swap regressions. Fresh physical validation passed: **111/111 tests**, manifest/safety validation, audio preflight, shell syntax and installer dry-runs; exit 0.


Alpha.50 removes the path-based pre-check for an absent restore journal. Status now determines journal absence by walking pinned no-follow directory descriptors, avoiding a race that could report “no pending restore” while the backup path is concurrently replaced. A deterministic regression covers parent-symlink insertion during the check. Physical validation passed: **112/112 tests**, manifest/safety validation, audio preflight, shell syntax and installer dry-runs; exit 0.


Alpha.51 adds subprocess integration drills for the real recovery CLI: complete snapshot/restore lifecycle, rollback after an injected directory-sync failure, and a simulated process interruption with read-only journal inspection and fail-closed retry. All 115 tests passed on the registered self-hosted runner; the drills use disposable homes and do not validate live desktop recovery or physical power-loss behavior. M3 remains open.


Alpha.52 extends subprocess recovery integration: rollback-sync uncertainty retains the pending journal and blocks retries; rollback after restoring a previously absent config removes the partial file; and snapshot publication-sync failure is reported as durability-unconfirmed while the published snapshot remains independently verifiable. All 118 tests passed on the registered self-hosted runner. Fault injection does not simulate physical power loss or prove storage-device durability. M3 remains open.


Alpha.53 hardens the restore-journal publication boundary: if the atomic rename succeeds but the backup-directory fsync fails, the command reports crash durability as unconfirmed, confirms the config was not replaced, and retains the journal for inspection. The new subprocess drill verifies status classification and fail-closed retry. All 119 tests passed on the registered self-hosted runner. M3 remains open.


Alpha.54 distinguishes a journal unlink from durable cleanup: if the backup
directory cannot be synced after unlink, the CLI reports that the journal is
absent in the current namespace but may reappear after a crash. An isolated
subprocess drill covers this boundary; it does not simulate physical power
loss. M3 remains open.


Alpha.55 removes machine-specific storage identifiers from the tracked tree. Local storage allowlists are ignored by Git, and CI uses synthetic fixtures with privacy-preserving dry-run output.


Alpha.56 adds a separately gated, non-destructive real-host recovery acceptance workflow. It creates and verifies one private snapshot of the allowlisted Hyprland Lua config, checks restore plan-only behavior, and proves the active config remained unchanged.


## Alpha.57 — read-only diagnostics and package inventory

The real-host acceptance script is designed for the active Arch desktop user's terminal. It runs the allowlisted diagnostics collector with output captured in memory, checks its expected sections and re-applies the best-effort redactor as a safety check. Diagnostic output is not written to disk or uploaded.

It then runs the Pacman inventory tool using only `pacman -Q`, `pacman -Qqe` and `pacman -Qm`. One private local JSON inventory is retained under `~/.local/share/arch-hyprland-desktop/inventories`; the directory is mode 0700 and the file mode 0600. The acceptance checks schema, package rows and aggregate counts without printing package names, versions, report contents or private paths. No package, service, mount or active desktop configuration changes are performed. The protected `/mnt/storage` location is not accessed.

Run automated tests first, then `python scripts/ci/host_readonly_acceptance.py` from the active desktop user's terminal. M3 remains open; no whole-system recovery or stable-release claim is made.


## Project update journal (Alpha.58)

The installer records each project-update phase in a private local journal and
captures a Pacman inventory before system changes. Inspect incomplete runs with:

```bash
python scripts/maintenance/project-update-transaction.py --status
```

The journal is an execution record, not a whole-system rollback engine. Package,
Flatpak, service and mount changes are not automatically reversed. The
Hyprland Lua config is deployed last through its dedicated snapshot/rollback
transaction. Alpha.58 automated validation passed (144/144 tests); read-only real-host acceptance is pending.


## Alpha.59 — M3 serialization and consolidated desktop acceptance

Project updates are protected by a private advisory lock, preventing two installer
runs from overlapping. A process-level termination drill verifies that the durable
phase journal remains inspectable and that the operating-system lock is released
after the process exits. The final config-deployment failure path is also verified
to remain recorded as a partial failure, with config rollback delegated to the
dedicated config transaction.

After all runner tests pass, perform the consolidated, non-destructive M3 desktop
acceptance from the active Arch user's terminal:

```bash
python scripts/ci/host_m3_acceptance.py
```

It reuses the existing private safety snapshot and package inventory; it does not
create new snapshots, inventories or transaction journals. Diagnostics and the
current Pacman inventory remain in memory. Backup verification, restore plan-only,
project-update status/dry-run, and config-deployment dry-run are checked together.
The script verifies that the active Hyprland config and inspected private artifacts
remain unchanged. It never invokes installer or restore `--apply`, changes
packages/services/mounts/boot state, or accesses the protected storage location.
