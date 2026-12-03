# M3 — Backup, Recovery, Rollback and Diagnostics

> **Storage-policy update (2026-12-03):** The former project-wide `/mnt/storage` exclusion recorded in the historical M3 test and acceptance log has been retired. Current installer behavior is documented in [storage discovery and automatic mounting](../storage-safety.md). This does not expand recovery scope: the backup tool still covers only the project-managed Hyprland configuration.

**Implementation and owner acceptance state:** PASS within the documented allowlisted configuration backup/restore scope. The owner confirmed backup creation and successful restoration of a test configuration on 2026-12-03. This is not whole-system recovery.

## Design constraints

- Reliability and data preservation take priority over feature coverage.
- Backups are explicit, verifiable and stored under the current user's home directory by default.
- Restore is plan-only unless the user supplies `--apply`.
- The maintenance tool must run as the normal desktop user, never with `sudo`.
- Restore accepts only known project-managed paths and verifies SHA-256 before writing.
- Symlink paths, unknown manifest paths, checksum mismatches, paths outside the user's home, and unsafe file permissions are rejected. Only owner-private or non-world-writable configuration modes (0600, 0640, 0644) are accepted.
- No package changes, service restarts, boot changes, partitioning, formatting, mount traversal or network activity.
- `/mnt/storage` is protected and must never be read, traversed, backed up, restored to, or modified.

## First implementation: allowlisted Hyprland configuration snapshot

The initial scope is intentionally narrow: `~/.config/hypr/hyprland.lua`, when present. It does not claim to back up the whole home directory, system configuration, installed packages, application data, external volumes or secrets.

Create a snapshot:

```bash
python scripts/maintenance/backup-recovery.py create
```

Verify an existing snapshot:

```bash
python scripts/maintenance/backup-recovery.py verify ~/.local/share/arch-hyprland-desktop/backups/snapshot-TIMESTAMP
```

Preview a restore (no changes):

```bash
python scripts/maintenance/backup-recovery.py restore ~/.local/share/arch-hyprland-desktop/backups/snapshot-TIMESTAMP
```

Perform the explicitly requested restore:

```bash
python scripts/maintenance/backup-recovery.py restore ~/.local/share/arch-hyprland-desktop/backups/snapshot-TIMESTAMP --apply
```

The restore operation first creates a safety snapshot of the current allowlisted file, then writes only the selected file using a temporary file, fsync, atomic replacement and parent-directory fsync. It does not reload Hyprland; the user decides when to reload or log out.

## Automated evidence

The unit tests cover snapshot creation, checksum verification, plan-only restore, explicit restore, preservation of the pre-restore file, checksum tampering rejection, symlinked payload rejection and rejection of snapshot sources outside the user's home directory. The existing physical CI discovers the new tests through `python -m unittest discover -s tests -v`.

## Remaining M3 work

1. Keep the backup scope limited to the documented Hyprland Lua configuration until any additional path has an owner, sensitivity classification, restore semantics and independent tests.
2. **Completed:** capture Pacman package inventory as private metadata before system changes. Alpha.57 passed real-host validation with 535 package records; the inventory is not an installer or package rollback mechanism.
3. **Alpha.58 implementation:** record project-managed installer phases in a private durable journal, link the pre-change inventory, and expose read-only status for interrupted or failed runs. Automated and real-host acceptance are pending.
4. **Alpha.58 implementation:** run the tested Hyprland configuration deployment transaction as the final installer stage. It remains limited to the one allowlisted config file; package databases and system state are not rolled back.
5. **Completed:** define the allowlisted diagnostics contract and verify real-host output stays in memory and passes the best-effort redaction check. Alpha.57 passed.

## Completion gate

M3 remains open until the journal and final-stage config transaction pass the complete automated suite and real-host acceptance, backup integrity and restore drills remain green, failed project-update states are inspectable, and recovery/diagnostics documentation matches tested behavior. No whole-system or power-loss recovery guarantee is claimed.

## Recovery hardening increment (alpha.16)

The restore path now rejects group/world-writable or executable config modes, and snapshot creation refuses a source file with unsafe permissions. After atomic replacement, the containing directory is fsynced to improve rename durability. Tests exercise malicious manifest permission metadata and unsafe source permissions. This improves crash safety but does not replace a full power-loss recovery drill.

## Recovery drill hardening (alpha.17)

The alpha.17 drill suite uses disposable temporary homes and synthetic configuration
files. It never targets the interactive user's home or the live Hyprland configuration.
Run it with the complete suite:

```bash
python -m unittest discover -s tests -v
```

The regression matrix exercises malformed JSON and duplicate JSON keys; duplicate
file records and invalid manifest schema/scope; missing, truncated and corrupted
payloads; traversal and unexpected paths; symlink payloads and FIFO/special objects;
failed temporary-file replacement; and parent-directory fsync failure with rollback.

Restore validation fixes manifest and record schemas, rejects duplicate JSON keys,
requires the supported format version and scope, accepts only allowlisted paths,
validates lowercase SHA-256 metadata and non-negative integer sizes, requires regular
payload files, and permits only modes 0600, 0640 or 0644.

The write path stages a temporary file in the destination directory, flushes and
fsyncs it, atomically replaces the destination and fsyncs the parent directory. If
directory sync fails after replacement, the tool attempts to restore the exact
pre-restore file from the safety snapshot (or remove a newly created destination).
If rollback itself fails, it reports that rollback could not be confirmed. No
software can guarantee recovery after a filesystem or hardware failure that also
prevents rollback.

### Simulated failed-update rollback

The automated rollback scenario is a controlled test, not an updater integration.
It creates a disposable home, snapshots a known-good configuration, writes a
simulated bad update, and restores the known-good snapshot. It does not prove rollback
of package databases, boot entries, system services or arbitrary application state.

### Diagnostics redaction

Sanitize captured diagnostic text before sharing:

```bash
bash scripts/host/collect-baseline.sh | python scripts/maintenance/redact-diagnostics.py
bash scripts/host/collect-hardware-status.sh | python scripts/maintenance/redact-diagnostics.py
```

The filter covers common MAC addresses, IPv4 and IPv6 addresses (including IPv6
interface zone identifiers), UUIDs, serial/service-tag/asset-tag/machine-id labels,
home/root paths, mount and removable-media paths, device-by-id/device-by-UUID paths
and user runtime paths. It is best-effort: unusual identifier formats, hostnames,
usernames embedded in arbitrary text and proprietary hardware identifiers may
remain. Review sanitized output before publishing; never paste raw diagnostics into
public issues.

### Guarantees and limitations

- Every destructive regression test creates a temporary directory/home and removes
  it on completion.
- Tests do not invoke the installer, mount filesystems, restart services, reload
  Hyprland or access external storage.
- The protected `/mnt/storage` path is only represented as a constant/pattern or
  synthetic test text; drills never stat, list, open or traverse it.
- SHA-256 provides integrity checking, not encryption or authenticity. An attacker
  able to rewrite both manifest and payload can create a new internally consistent
  snapshot; signatures and key management are out of scope.
- Atomic rename and fsync improve local consistency but cannot promise survival
  against every controller, device, filesystem or power-loss failure.
- Only the allowlisted Hyprland Lua file is backed up. This is not a whole-system
  backup and does not restore packages, services, boot configuration, application
  data, secrets or external volumes.
- Physical validation must run as the normal unprivileged user. Never use sudo or
  test `restore --apply` against the working desktop.


## Snapshot durability hardening (alpha.18)

Snapshot creation now flushes each copied payload and the manifest, then fsyncs
staged payload directories and the staging directory before atomically publishing
the snapshot. It finally fsyncs the backup-root directory so the published
snapshot name is persisted as far as the filesystem supports.

If payload or staging-directory fsync fails before publication, the incomplete
staging directory is removed and no snapshot is published. If the final
backup-root fsync fails after rename, the tool reports that the snapshot exists
but its crash durability is unconfirmed; it deliberately does not claim success
or silently delete the visible snapshot. Verify that snapshot before relying on
it.

These checks improve ordering and error reporting; they do not guarantee survival
of every power-loss, controller-cache, filesystem or hardware failure. The new
tests assert the fsync sequence, cleanup before publication, and explicit
handling of uncertain durability after publication.


## alpha.19 correction

The alpha.18 physical validation exposed a manifest serialization regression: the writer appended a literal backslash-n sequence, causing JSON parsing to fail for every newly created snapshot. This is corrected to append an actual newline. The snapshot durability test now checks the staged paths passed to fsync, because those paths are renamed when the completed snapshot is atomically published. The end-to-end create/verify tests exercise the serialized manifest. Alpha.18 is considered failed; alpha.19 requires a fresh physical validation before it can be accepted.



## alpha.20 correction

The alpha.19 physical run confirmed that manifest creation and verification, corruption rejection, and the snapshot durability checks now pass. One recovery-drill test still failed because its injected `os.fsync` fault was triggered during creation of the pre-restore safety snapshot, before the intended restore-commit failure. The test now identifies the destination configuration directory by its open file descriptor's device/inode and injects the failure only at the restore commit; the subsequent rollback sync is allowed to complete. This isolates the fault to the operation the test claims to exercise. A fresh complete physical run is required before acceptance.


## Diagnostics redaction expansion — alpha.21

The best-effort text filter now additionally recognizes common credential-bearing fields (Authorization: Bearer/Basic, password/passphrase, API keys, access and refresh tokens, client and secret keys), common GitHub/OpenAI-style and AWS access token prefixes, HTTP(S) URL user/password credentials, and PEM/OpenSSH private-key blocks. Regression tests verify these patterns are removed while the existing non-sensitive diagnostic preservation test remains in place.

This is still not a secret-scanning guarantee. Unknown token formats, secrets split across lines, binary artifacts, shell-escaped values, environment dumps, hostnames, usernames and arbitrary application-specific fields may escape detection. Collectors must still use an explicit allowlist, avoid environment dumps and avoid collecting private key files. Review sanitized output before sharing; never treat redaction as permission to publish raw diagnostic bundles.


## Controlled config deployment transaction — alpha.22

The unified installer now routes the Hyprland Lua deployment through `scripts/maintenance/config-deploy-transaction.py`. Its dry-run is plan-only. On apply, it creates a verified allowlisted snapshot when the destination already exists, writes an atomic transaction record under `~/.local/share/arch-hyprland-desktop/transactions`, then invokes the existing config deployer. Successful deployment records `committed`. A failed deployment restores the prior snapshot; on a first deployment with no prior file, it removes only a regular destination whose bytes exactly match the repository source. The record is marked `rolled_back` or `rollback_failed`.

This is deliberately a configuration-deployment transaction, not a whole-installer transaction. It does not roll back pacman or Flatpak operations, package databases, services, boot entries, mounts or system upgrades. It currently requires the default `~/.config` location; custom `XDG_CONFIG_HOME` is rejected rather than risking a snapshot of a different file. Tests use disposable temporary homes and mocked deployment results to exercise dry-run, commit, failed-update restore and first-deployment cleanup.


## Alpha.22 validation failure and alpha.23 correction

The alpha.22 physical run failed during import of `test_diagnostics_redaction`: the credential-field regex used conflicting quote delimiters and caused a Python `SyntaxError` (unterminated string literal). The transaction tests shown in that run passed, but the overall `make test` failed with exit code 2. Alpha.23 changes that expression to a triple-quoted raw regex. The fix is committed, but remains unvalidated until the full test suite and shell syntax checks pass on the exact alpha.23 head.


## Alpha.23 physical validation — passed

A fresh shallow clone of the exact branch head was tested on the user's physical Arch workstation after correcting the alpha.22 syntax error. Manifest validation passed (33 unique base packages), all **67 unit tests passed** with zero failures/errors, shell syntax checks passed, and the final validation exit code was **0**. The earlier alpha.22 failed run remains recorded above and is not counted as successful evidence. This validates the alpha.23 test suite and scripts; it is not a whole-system rollback or power-loss guarantee.


## Read-only package inventory capture — alpha.24

Before the unified installer performs its first package/system change, it now runs `scripts/maintenance/package-inventory.py` as the normal desktop user. The tool uses only local read-only Pacman queries (`-Q`, `-Qqe`, `-Qm`) and records installed package names/versions, explicit-versus-dependency install reason, architecture, timestamp and whether each package is foreign to the currently configured sync databases. That last field is deliberately not described as an AUR classification. The JSON inventory is written atomically with mode 0600 under `~/.local/share/arch-hyprland-desktop/inventories/`. If any query fails or returns inconsistent data, capture stops and the installer does not proceed to upgrades.

This is recovery metadata, not a package rollback mechanism. It does not save package archives, repository snapshots, pacman configuration, keys, or dependency state, and it never installs, removes, downgrades or restores packages. The dry-run path does not create an inventory. Tests mock Pacman and verify read-only arguments, parsing, failure behavior, restrictive permissions, symlink refusal and installer ordering.


## Alpha.24 physical validation — passed

Fresh shallow clone of the exact alpha.24 branch head tested on the user's physical Arch workstation. Manifest validation passed (33 unique base packages); **75 unit tests passed**, zero failures/errors; shell syntax checks passed; final validation exit code **0**. Package inventory tests confirmed read-only Pacman queries, parsing and consistency checks, failure-stop behavior, atomic mode-0600 output, symlink refusal and installer ordering. No package or system mutation was performed by this validation. Inventory is metadata only and does not provide package rollback.


## Allowlisted local diagnostics collector — alpha.25

Use `make diagnostics` (or run `python scripts/maintenance/collect-diagnostics.py`) to emit a small report to stdout. The collector uses a fixed command allowlist only: selected `/etc/os-release` fields, `uname -sr`, `pacman -Q`, and `systemctl --failed --no-legend --plain`. It invokes commands without a shell, supplies a minimal fixed environment, uses an eight-second per-command timeout, bounds each captured output section, and passes all text through the best-effort redactor. It refuses to run as root.

The collector does not inspect home directories, environment variables, disks, mount tables, `/mnt/storage`, device identifiers, browser data, private keys or application files. It does not create a report file, upload data or use the network. Output is displayed only in the terminal; the user must review it before sharing. The legacy host baseline/hardware collectors are separate local inventory tools and are not the safe shareable diagnostics interface. Tests verify the exact command allowlist, shell-free invocation, minimal environment, timeouts, output bounds, redaction and absence of file/network output paths. Redaction remains best-effort and does not guarantee arbitrary secrets are removed.


## Alpha.25 physical validation — passed

A fresh shallow clone of the exact alpha.25 branch head was tested on the user's physical Arch workstation. Manifest validation passed (33 unique base packages); **81 unit tests passed** with zero failures/errors; shell syntax checks passed; final validation exit code was **0**. This includes the alpha.25 collector's command allowlist, shell-free execution, minimal environment, timeout/output bounds, redaction and no-file/no-network-output tests. The validation used disposable test homes and synthetic files; no installer or recovery apply operation was run against the working desktop. It does not establish whole-system rollback, package rollback, or a power-loss guarantee. M3 remains open pending further recovery-edge-case work and independent acceptance review.


## Private snapshot artifacts — alpha.26

Recovery snapshots are private regardless of the source configuration file's original read permissions. The backup root is restricted to mode 0700, each published snapshot directory is created owner-only, copied payload files are set to mode 0600, and the manifest is set to mode 0600 before it is synced. This prevents a source file that is mode 0644 from becoming a world-readable backup artifact. Restore continues to apply the original validated mode recorded in the manifest to the destination configuration; the stored backup copy itself remains private. A regression test verifies all four permission boundaries using a deliberately world-readable synthetic source. The exact alpha.26 branch head passed fresh physical validation on the user's Arch workstation: manifest validation passed (33 unique base packages), **82 unit tests passed** with zero failures/errors, shell syntax checks passed, and final validation exit code was **0**. The new mode-0644-source regression passed, verifying owner-only backup/snapshot directories (0700) and private copied payload/manifest files (0600). The run used a fresh shallow clone and disposable test homes; it did not run installer/recovery apply or modify the working desktop. M3 remains open; this is not a whole-system rollback or power-loss guarantee.


## Restore payload race hardening — alpha.27

Restore no longer assumes that a payload remains the same file between initial snapshot verification and the later copy. The restore and rollback copy paths open payloads with no-follow semantics, require a regular file from the opened descriptor, and recompute both size and SHA-256 while copying into the temporary destination file. A payload swapped for a symlink or modified after initial verification is rejected before atomic replacement. The regression test swaps a verified payload for a symlink immediately after verification and confirms the live destination remains unchanged.

This narrows the final-component payload race. It is not a claim of protection against every concurrent filesystem attacker or parent-directory replacement race; directory-descriptor-relative traversal remains outside this increment. M3 remains open.


## Alpha.27 physical validation failure and alpha.28 correction

The first fresh physical validation of alpha.27 passed manifest validation and 82 of 83 unit tests. The new symlink-swap drill reached the intended no-follow rejection and the restore path preserved the original destination, but the test asserted the inner helper message against the public exception. The restore API correctly wraps that cause in its established `Restore failed; original configuration preserved ...` safety error. Alpha.28 updates the regression to assert the public error contract and independently verify that its chained cause is the expected payload-safety rejection. The alpha.27 run is therefore recorded as failed overall; alpha.28 requires a fresh complete physical validation. No installer or live-desktop recovery apply was run.


## Alpha.28 physical validation and alpha.29 correction

The alpha.28 fresh physical run passed manifest validation and 82 of 83 tests. The payload-swap test confirmed the public restore error and its chained safety cause, but its final unchanged-content assertion accidentally expected a literal backslash followed by `n`, rather than a newline. The observed destination content was correct; the test expectation was wrong. Alpha.29 corrects the expected newline. Alpha.28 is recorded as failed overall; alpha.29 requires a fresh complete physical validation. No installer or live-desktop recovery apply was run.


## Alpha.29 physical validation — passed

A fresh shallow clone of the exact alpha.29 branch head was tested on the user's physical Arch workstation. Manifest validation passed (33 unique base packages); **all 83 unit tests passed** with zero failures/errors; shell syntax checks passed; final validation exit code was **0**. The symlink-swap recovery drill now verifies the public wrapped restore error, chained safety cause and unchanged destination content with the correct newline expectation. The alpha.28 failed run remains recorded above and is not counted as successful evidence. Tests used disposable temporary homes and synthetic files; no installer or recovery apply ran against the working desktop. No reboot, logout, service change, mount operation or protected-storage access was performed. This validates the alpha.29 test suite and scripts, not whole-system rollback, package rollback, or power-loss recovery. M3 remains open pending further recovery-edge-case coverage and independent acceptance review.


## Alpha.30 — manifest no-follow hardening

Snapshot manifest loading now opens the manifest with `O_NOFOLLOW` where supported, validates regular-file type with `fstat` on the opened descriptor, and parses bytes read from that descriptor. This avoids checking one pathname object and then following a replacement symlink during a later path-based read. A regression test swaps the manifest for a symlink immediately before the open and verifies rejection. This narrows the final-component manifest race; it is not a guarantee against all concurrent parent-directory mutation. Alpha.30 physical validation is pending; the next fresh physical run must pass manifest validation, all unit tests, and shell syntax checks.


## Alpha.30 physical validation — passed

A fresh shallow clone of the alpha.30 branch head was tested on the user's physical Arch workstation. Manifest validation passed (33 unique base packages); **all 84 unit tests passed** with zero failures/errors; shell syntax checks passed; final validation exit code was **0**. The new `test_manifest_replaced_by_symlink_during_open_is_rejected` regression passed, along with the existing payload symlink-swap, rollback, checksum, corruption, permissions, and fsync drills. Tests used disposable temporary homes and synthetic files; no installer or recovery apply ran against the working desktop. No reboot, logout, service change, mount operation or protected-storage access was performed. This validates the alpha.30 test suite and scripts, not whole-system rollback, package rollback, or power-loss recovery. M3 remains open pending further recovery-edge-case coverage and independent acceptance review.


## Alpha.31 — bounded manifest parsing

Snapshot manifest reads are now capped at 1 MiB. The reader requests at most one byte beyond the configured limit and rejects oversized content before UTF-8 decoding or JSON parsing, bounding memory consumed by untrusted manifest input. A regression test writes a manifest one byte over the limit and verifies a safe rejection. This complements alpha.30's descriptor-pinned no-follow open; it does not impose a general limit on payload size. Alpha.31 physical validation is pending.


## Alpha.31 physical validation — passed

A fresh shallow clone of the exact alpha.31 branch head was tested on the user's physical Arch workstation. Manifest validation passed (33 unique base packages); **all 85 unit tests passed** with zero failures/errors; shell syntax checks passed; final validation exit code was **0**. The new `test_oversized_manifest_is_rejected_before_parsing` regression passed, confirming that a manifest one byte over the 1 MiB limit is rejected before JSON parsing. The alpha.30 manifest no-follow regression and existing recovery, rollback, diagnostics, inventory and transaction tests also passed. Tests used disposable temporary homes and synthetic files; no installer or recovery apply ran against the working desktop. No reboot, logout, service change, mount operation or protected-storage access was performed. This validates the alpha.31 test suite and scripts, not whole-system rollback, package rollback, or power-loss recovery. M3 remains open pending further recovery-edge-case coverage and independent acceptance review.


## Alpha.32 — bounded JSON parser failure handling

The 1 MiB manifest bound limits input size, but a deeply nested JSON document can still exceed Python's JSON decoder recursion depth. Manifest loading catches `RecursionError` and converts it into the controlled manifest-read safety failure. The initial regression used 2,000 nested arrays; physical validation showed that the platform decoder accepted that depth and the later schema validator rejected the top-level array, so the assertion did not exercise the recursion handler. Alpha.32 is recorded as failed overall; the implementation change is retained for a stronger regression.

## Alpha.33 — deep-nesting regression correction

The regression now uses 12,000 nested arrays, still far below the 1 MiB manifest limit, to exceed the JSON decoder's recursion capacity on the target Python runtime. It verifies the documented refusal code, controlled manifest-read error and absence of an uncaught traceback. Production code is unchanged from alpha.32. Physical validation is pending.


## Alpha.33 physical validation failure and alpha.34 correction

The alpha.33 physical run passed manifest validation and 85 of 86 unit tests. The
12,000-level nested-array fixture was accepted by the target runtime's JSON
decoder, then rejected by the manifest schema validator. It therefore did not
exercise the `RecursionError` handler, and alpha.33 is recorded as failed overall.

Alpha.34 makes this regression deterministic: it creates a valid disposable
snapshot, launches the CLI in a child process, and injects `RecursionError`
directly at the JSON decoder boundary. The test verifies the public CLI refusal
(exit code 4), the controlled "Cannot read snapshot manifest" diagnostic, and
the absence of an uncaught traceback. This avoids relying on implementation-
dependent nesting limits across Python builds. Production code is unchanged;
alpha.34 physical validation is pending.


## Alpha.34 physical validation — passed

A fresh shallow clone of the alpha.34 branch was tested on the user's physical
Arch workstation. Manifest validation passed (33 unique base packages); **all
86 unit tests passed** with zero failures/errors; shell syntax checks passed;
final validation exit code was **0**. The deterministic
`test_manifest_json_recursion_error_is_rejected_without_traceback` regression
passed, confirming that an injected decoder `RecursionError` is converted to
the documented CLI refusal (exit code 4) without an uncaught traceback.

The earlier alpha.32 and alpha.33 failures remain recorded as failed and are
not counted as successful evidence. The alpha.33 run was from an older fixture;
the subsequent alpha.34 fresh clone is the successful run. Tests use disposable
temporary homes and synthetic files; no installer or recovery apply ran against
the working desktop. No reboot, logout, service change, mount operation or
protected-storage access was performed. This validates the alpha.34 test suite
and scripts, not whole-system rollback, package rollback, or power-loss
recovery. M3 remains open pending further recovery-edge-case coverage and
independent acceptance review.


## Alpha.35 — pin source files during snapshot capture

Snapshot creation previously validated an allowlisted source path and later copied
it by pathname. A concurrent final-component replacement between those operations
could change what object was copied. Alpha.35 opens the source with no-follow
semantics, validates regular-file type and permitted mode using `fstat` on the
opened descriptor, and copies bytes from that pinned descriptor. It compares
device, inode, size, modification time and change time before and after copying,
and checks the copied byte count against the initial size. A source swapped for
a symlink immediately before open must be rejected, with no snapshot published.

This narrows the final-component source replacement race and detects ordinary
in-place mutation during capture. It is not a claim of protection against every
concurrent parent-directory mutation or a hostile process capable of manipulating
filesystem metadata. The new regression uses a synthetic external sentinel and a disposable home.
Fresh physical validation passed: manifest validation (33 unique base packages),
all 87 unit tests, and shell syntax checks; final exit code 0. The new
`test_source_replaced_by_symlink_before_snapshot_open_is_rejected` regression
passed. Production restore behavior is unchanged. This validates the alpha.35
test suite and scripts, not whole-system rollback or power-loss recovery. M3
remains open pending further recovery-edge-case coverage and independent
acceptance review.


## Alpha.35 physical validation — passed

A fresh shallow clone of the exact alpha.35 branch head was tested on the
physical Arch workstation. Manifest validation passed (33 unique base
packages); **all 87 unit tests passed** with zero failures/errors; shell syntax
checks passed; final validation exit code was **0**. The new
`test_source_replaced_by_symlink_before_snapshot_open_is_rejected` regression
passed, confirming that a source replaced by a symlink immediately before the
no-follow open is rejected and no snapshot is published.

Tests used disposable temporary homes and synthetic files. No installer or
recovery apply ran against the working desktop. No reboot, logout, service
change, mount operation or protected-storage access was performed. This
validates the alpha.35 test suite and scripts, not whole-system rollback,
package rollback or power-loss recovery. M3 remains open pending further
recovery-edge-case coverage and independent acceptance review.


## Alpha.36 — pin source parent directories during traversal

Alpha.35 pinned the final source file descriptor but still resolved parent
directories by pathname. A concurrent replacement of an intermediate directory
with a symlink could therefore redirect the final open outside the intended
directory tree. Alpha.36 walks the allowlisted relative path from an opened home
directory descriptor. Each parent component is opened relative to the already
pinned descriptor using directory and no-follow flags; the final regular file
is opened relative to the pinned parent descriptor. The implementation fails
closed if the platform lacks the required descriptor-relative/no-follow
capabilities.

The new regression replaces the source's `.config` parent with a symlink
immediately before that component is opened. It verifies rejection, confirms
the external sentinel remains unchanged, and checks that no snapshot is
published. This closes the tested intermediate-component symlink traversal
race on the supported Linux platform; it does not claim protection against
every hostile concurrent mutation of the home directory's ancestors.
The first physical validation failed: 86 of 88 unit tests passed, while both new source-race regressions stopped at the capability precheck. The tests wrap `os.open` for deterministic fault injection; checking the wrapped function's identity against `os.supports_dir_fd` incorrectly reported descriptor-relative opening as unavailable. Alpha.36 is recorded as failed overall. Alpha.37 captures the platform capability at module import, before test hooks can wrap `os.open`; fresh physical validation passed: manifest validation (33 unique base packages), all 88 unit tests, and shell syntax checks; exit code 0. M3 remains open.


## Alpha.36 physical validation — failed

A fresh physical Arch run passed manifest validation but failed two of 88 unit tests: `test_source_parent_replaced_by_symlink_during_walk_is_rejected` and `test_source_replaced_by_symlink_before_snapshot_open_is_rejected`. Both failures occurred because the capability check compared the monkeypatched `os.open` test hook against `os.supports_dir_fd`, rather than checking the platform's original capability. The tests therefore stopped before executing their race simulations. Alpha.36 is not accepted as a pass. No installer or recovery apply ran against the working desktop.

## Alpha.37 — stable descriptor-relative capability detection

The platform's `os.open` descriptor-relative capability is now captured when the recovery module is imported. Runtime checks use that captured capability instead of comparing a potentially wrapped function object. This preserves fail-closed behavior on platforms without `dir_fd` support while allowing deterministic fault-injection wrappers to exercise the source traversal code. The parent-directory regression is retained; the final-component regression's fault-injection hook now intercepts the descriptor-relative filename and checks the corresponding controlled rejection. Both attack simulations must now execute. Fresh physical validation is pending.


## Alpha.37 physical validation — passed

A fresh shallow clone of `m3/recovery-drills-alpha.17` was validated on the physical Arch workstation. Manifest validation passed with 33 unique base packages; all 88 unit tests passed, including `test_source_parent_replaced_by_symlink_during_walk_is_rejected` and `test_source_replaced_by_symlink_before_snapshot_open_is_rejected`; shell syntax checks passed; final exit code was 0. The earlier alpha.36 run remains recorded as failed and is not counted as a pass. No installer or recovery apply ran against the working desktop.


## Alpha.38 — pinned payload verification

Snapshot verification now opens each payload with no-follow semantics, checks regular-file type using `fstat`, and computes size and SHA-256 from the same pinned descriptor. This closes the verification-time gap between a path-based `lstat`/hash sequence. A regression swaps the payload for a symlink immediately before open and requires controlled rejection. Fresh physical validation is pending.


## Alpha.38 physical validation — failed/incomplete

A fresh physical Arch run passed manifest validation (33 unique base packages), but the test suite did not complete successfully. `test_snapshot_checksum_mismatch_is_rejected` failed because the implementation's checksum diagnostic used different capitalization from the established assertion. The subsequent `test_fifo_payload_is_rejected_without_opening_it` blocked: `O_NOFOLLOW` prevents symlink traversal but does not make opening a FIFO nonblocking. The user interrupted the run. Although the shell cleanup trap printed exit code 0, that status does not represent a completed test suite; alpha.38 is not accepted as passed.

## Alpha.39 — nonblocking payload opens and bounded drills

Payload verification and restore-copy opens now include `O_NONBLOCK` alongside `O_NOFOLLOW`, allowing the opened descriptor to be checked with `fstat` and a FIFO to be rejected without waiting for a writer. The checksum diagnostic now matches the established public test contract. Recovery-drill subprocesses have a 10-second timeout so an unexpected hang becomes a bounded test failure instead of stalling the suite. Fresh physical validation is pending. These changes do not broaden the backup scope or permit access to protected storage.


## Alpha.39 physical validation — failed

Fresh physical Arch validation passed manifest validation (33 unique base packages), but **4 of 89 unit tests failed** and `make test` exited 2. The FIFO test no longer blocked, confirming the nonblocking open change addressed the hang. The failures were `test_snapshot_checksum_mismatch_is_rejected`, `test_fifo_payload_is_rejected_without_opening_it`, `test_missing_payload_is_rejected`, and `test_truncated_or_corrupted_payload_is_rejected`. The common cause was a broad `SafetyError` wrapper in `load_and_verify`, which replaced precise payload verification diagnostics with a generic message. The checksum diagnostic also treated size mismatch separately from digest mismatch, contrary to the existing truncated-payload test contract. Alpha.39 is not accepted as passed.

## Alpha.40 — preserve precise payload rejection reasons

`load_and_verify` now propagates the specific `SafetyError` from pinned payload verification instead of replacing it with a generic message. Missing files, non-regular objects (including FIFOs), and checksum/size mismatches therefore retain distinct controlled diagnostics. A size or digest mismatch is reported as a checksum mismatch to preserve the established verification contract. The symlink-swap regression now asserts the specific no-follow open refusal. Both backup and recovery test subprocess helpers have bounded 10-second timeouts. Fresh physical validation is pending.


## Alpha.40 physical validation — passed

A fresh shallow clone of `m3/recovery-drills-alpha.17` was tested on the physical Arch workstation. Manifest validation passed with 33 unique base packages. All 89 unit tests passed, including checksum mismatch, FIFO rejection without blocking, missing payload, truncated/corrupted payload, and payload symlink-swap regressions. Shell syntax checks passed and the final exit code was 0. The earlier alpha.38 incomplete run and alpha.39 four-test failure remain recorded accurately and are not counted as successful validation. No installer or recovery apply ran against the working desktop.


## Transaction launch-failure and record privacy hardening — alpha.41

The configuration deployment transaction now distinguishes a deployment process that
could not be started from a process that started and returned a failure status. If
process creation raises an operating-system error, the pre-deployment configuration
is left untouched, the transaction record is finalized as `not_started`, and the
launch exception class is recorded without copying host-specific error text. This
avoids misclassifying a process-launch failure as a deployment rollback.

The transaction log directory is explicitly set to mode `0700`, including when an
older directory already exists with broader permissions. Individual records continue
to be written through a private temporary file, flushed, atomically replaced and
followed by a directory fsync.

Regression tests inject a process-launch failure and verify that the configuration
bytes remain unchanged, the record says `not_started`, and no deployment exit code
is claimed. A separate test starts with a mode-`0755` transaction directory and
verifies that the transaction helper restricts it to mode `0700`.

These tests use disposable homes and mocked subprocess execution. They do not run
the installer or modify the interactive desktop. Fresh physical validation of the
alpha.41 commit is required; this increment does not establish full installer,
package, service, boot or system rollback.


## Alpha.42 — persist final restore permissions before publication

Restore and rollback now fsync each staged file again after applying its manifest-prescribed mode and before atomic replacement. The initial data flush alone did not persist a later chmod metadata change. Regression coverage verifies post-chmod restore fsync, preservation of the original destination when that fsync fails, and post-chmod fsync of rollback copies. Tests use disposable temporary homes and synthetic files. Fresh physical validation passed on the physical Arch workstation: manifest validation confirmed 33 unique base packages; all 93 unit tests passed, including the post-chmod restore metadata fsync, failure-preservation, and rollback metadata durability regressions; shell syntax checks passed; final exit code 0. Tests used disposable temporary homes and synthetic files. Restore scope remains the single allowlisted Hyprland Lua configuration; this does not establish whole-system or power-loss recovery.


## Alpha.43 — durable interrupted-restore journal

Before publishing a restored configuration, the tool writes a private
`restore-pending.json` intent record under the backup root, fsyncs the record,
atomically publishes it, and fsyncs the backup-root directory. Only then may the
staged configuration replace the live file. The destination directory is synced
before the journal is removed. A subsequent restore fails closed if a pending
journal remains; it does not guess whether interruption happened before or after
the atomic replacement. A rollback whose directory sync cannot be confirmed
retains the journal for explicit inspection.

Seven regression tests cover journal publication ordering, journal-directory fsync
failure before replacement, interruption immediately after replacement, refusal
to overwrite an unfinished transaction, cleanup ordering after destination sync,
journal retention when rollback durability is uncertain, and private journal
permissions. The journal records only the allowlisted relative path, snapshot
location relative to the user's home, hashes and original mode metadata. It is not
an automatic power-loss recovery engine: an interrupted transaction requires
inspection before another restore. Fresh physical validation is pending.


## Alpha.44 — regression-test corrections

The alpha.43 physical run executed 100 tests with 98 passing and two failures in newly added tests. Alpha.44 corrects the newline fixture in the interruption test and adjusts the rollback fault injection to fail the initial post-replacement directory sync, thereby entering the rollback path, and fail the rollback sync as intended. Fresh physical validation passed: 100/100 unit tests, manifest validation, shell syntax checks, exit code 0. The optional Discord Flathub fallback was unavailable and correctly reported as blocked; this did not fail validation.


## Alpha.45 — read-only interrupted-restore inspection

The new status command validates a pending restore journal using a bounded no-follow regular-file read, requires private journal permissions, rejects duplicate JSON keys and inconsistent metadata, verifies the referenced snapshot and payload, and compares the current allowlisted configuration against the recorded intended and original checksums. It is strictly read-only: it does not clear the journal, roll back, or resume a transaction. Regression tests cover the no-journal path, read-only state classification, duplicate-key rejection, and symlink rejection. Fresh physical validation is pending.


## Alpha.46 — status classification fixture correction

Alpha.45 physical validation ran 104 tests: 103 passed and one new read-only status test failed. The test fixture accidentally created the intended snapshot from the same bytes as the recorded original configuration, so its expected classification was ambiguous. Alpha.46 creates a distinct intended snapshot, then restores the original bytes before inspecting the journal. Fresh physical validation on `arch-desktop-primary` passed all **104/104 tests**, manifest and safety validation, audio-profile dry-run, shell syntax, and installer dry-runs. Exit code: **0**. The failed Alpha.45 run remains documented and is not counted as a pass.

## Alpha.47 — pending restore journal boundary tests

Alpha.47 adds isolated regression tests for read-only journal inspection rejecting a FIFO without blocking, a journal larger than the 1 MiB limit before JSON parsing, and a journal whose permissions are not owner-private mode 0600. These tests use only synthetic objects inside disposable test homes; they do not perform recovery, change the live desktop, or access external storage. Fresh physical validation is pending.


## Alpha.47 physical validation — passed

The existing `arch-desktop-primary` self-hosted runner validated the exact
alpha.47 commit. Manifest and safety validation passed with 33 unique base
packages; **all 107 unit tests passed**, including the FIFO, 1 MiB size-bound
and private-permission journal regressions. Audio-profile preflight, shell
syntax validation and installer dry-runs also passed. Workflow exit code: **0**.
Run: https://github.com/sunxsaturn/Ouroboros/actions/runs/46322077026.
No privileged apply operation was run.

## Alpha.48 — pin restore-journal directory traversal

Read-only status inspection now opens the pending journal by walking from a
pinned home-directory descriptor. Each intermediate directory is opened with
directory and no-follow flags; the final journal is opened relative to the
pinned parent with no-follow and nonblocking flags. The operation fails closed
when descriptor-relative opening is unavailable. This prevents a concurrent
replacement of the backup directory or final journal with a symlink from
redirecting the inspection outside the intended path.

Two deterministic regressions replace (1) the backup directory and (2) the
journal itself with symlinks immediately before the corresponding descriptor-
relative open. Both require controlled refusal and verify that an external
sentinel remains unchanged. Tests use disposable temporary homes and synthetic
files only. Fresh physical validation is pending.


## Alpha.48 physical validation — passed

The exact alpha.48 branch head was validated by the existing
`arch-desktop-primary` self-hosted runner. Manifest and safety validation
passed with 33 unique base packages; **all 109 unit tests passed**, including
both new journal parent-directory and final-component symlink-swap regressions.
Audio-profile preflight, shell syntax validation and installer dry-runs passed;
workflow exit code: **0**. Run:
https://github.com/sunxsaturn/Ouroboros/actions/runs/46322706834.
The tests used disposable temporary homes and synthetic external sentinels.
No privileged apply operation was run. M3 remains open.


## Alpha.49 — pin current configuration during status hashing

Read-only restore-journal inspection now hashes the current allowlisted
configuration through a descriptor-relative walk from the pinned home
directory. Intermediate directories and the final file are opened with
no-follow semantics; the final open is nonblocking and the descriptor must
refer to a regular file. The file's device, inode, size, modification time and
change time are compared before and after hashing so concurrent in-place
changes fail closed. A missing allowlisted file remains distinguishable from
an unsafe path.

Two deterministic regressions replace the configuration's parent directory
and the final configuration file with symlinks immediately before their
respective opens. Both require controlled refusal and verify that an external
sentinel is unchanged. Tests use disposable temporary homes and synthetic
files only. Fresh physical validation is pending.


## Alpha.49 physical validation — passed

The exact alpha.49 branch head was validated by the existing
`arch-desktop-primary` self-hosted runner. Manifest and safety validation
passed with 33 unique base packages; **all 111 unit tests passed**, including
the current-configuration parent-directory and final-component symlink-swap
regressions. Audio-profile preflight, shell syntax validation and installer
dry-runs passed; workflow exit code: **0**. Run:
https://github.com/sunxsaturn/Ouroboros/actions/runs/46322926898.
The tests used disposable temporary homes and synthetic external sentinels.
No privileged apply operation was run. M3 remains open.


## Alpha.50 — make the no-pending-journal decision race-safe

The read-only status command no longer checks journal absence through
path-based `exists()` and `is_symlink()` calls before opening it. It now
walks the home-relative backup path using pinned directory descriptors and
no-follow flags, then opens the final journal relative to the pinned parent.
A missing component or journal means no pending transaction; symlink swaps,
permission failures and other unsafe path changes fail closed. This avoids
silently reporting “no pending restore” based on a path check that became
stale before inspection.

A deterministic regression inserts a symlink at the backup path immediately
before the descriptor-relative parent open and requires a controlled safety
error. Existing no-journal coverage continues to verify that a genuinely
absent backup tree is not created or modified. Fresh physical validation is
pending.


## Alpha.50 physical validation — passed

The exact alpha.50 branch head was validated by the existing
`arch-desktop-primary` self-hosted runner. Manifest and safety validation
passed with 33 unique base packages; **all 112 unit tests passed**, including
the regression that inserts a symlink at the previously absent backup parent
during status inspection. Audio-profile preflight, shell syntax validation and
installer dry-runs passed; workflow exit code: **0**. Run:
https://github.com/sunxsaturn/Ouroboros/actions/runs/46323190953.
The no-journal path remained read-only and did not create the backup tree.
No privileged apply operation was run. M3 remains open.


## Alpha.51 — subprocess recovery integration drills

A separate integration suite now drives the actual backup/recovery CLI in fresh
subprocesses with a disposable temporary HOME. It covers the complete create,
verify, plan-only restore and explicit restore lifecycle, including verification
of the pre-restore safety snapshot.

Two fault-injected subprocess scenarios exercise filesystem behavior across
process boundaries:

- A destination-directory sync failure after replacement triggers the real
  rollback path. The test verifies that the pre-restore bytes are restored and
  the pending journal is cleared only after the rollback directory sync succeeds.
- An abrupt process termination immediately after atomic replacement, before
  destination-directory sync, leaves the durable pending journal. A separate
  status process validates and classifies the journal without changing it, and
  another restore process refuses to proceed while the transaction is pending.

All scenarios use synthetic configuration bytes in disposable temporary homes.
The interruption is a deterministic process-exit simulation, not a physical
power-cut or storage-device failure test. These drills do not touch the
interactive user's HOME, the active Hyprland configuration, or /mnt/storage.

### Alpha.51 CI validation — passed

The exact alpha.51 test commit was executed by the registered self-hosted
runner arch-desktop-primary (labels: self-hosted, linux, x64, arch-desktop).
Manifest/safety validation passed; **all 115 tests passed**, including the three
new subprocess integration drills. Audio-profile preflight, shell syntax
validation and installer dry-runs also passed. Workflow exit code: **0**. Run:
https://github.com/sunxsaturn/Ouroboros/actions/runs/46323574850.

This confirms execution on that registered runner, not that the scenarios
modified or validated the live desktop. No privileged installer or recovery
apply operation was run. M3 remains open.


## Alpha.52 — rollback uncertainty and missing-original drills

Two additional subprocess integration cases exercise recovery branches that
were previously covered only indirectly:

- If both the restore replacement's directory sync and the subsequent rollback
directory sync fail, the command reports that rollback cannot be confirmed,
retains the pending journal, and refuses another restore. A separate read-only
status process validates the journal and classifies the current bytes against
the recorded pre-restore state without changing either file.
- If the allowlisted configuration was absent before restore, and the
post-replacement directory sync fails, rollback removes the newly created
configuration, syncs the parent directory, and clears the journal only after
that succeeds.

A further snapshot-publication test injects failure syncing the backup-root
directory after the snapshot rename. The CLI reports that crash durability is
unconfirmed, leaves the published snapshot visible for explicit verification,
and the independent verify command confirms its contents. The snapshot is not
silently represented as durably committed.

All cases use synthetic data and disposable temporary homes. Injected sync
failures validate application behavior, not actual device-cache, filesystem,
or power-loss guarantees.

### Alpha.52 CI validation — passed

The exact alpha.52 test commit was executed by the registered self-hosted
runner arch-desktop-primary. Manifest/safety validation passed; **all 118 tests
passed**, including the three new subprocess integration cases. Audio-profile
preflight, shell syntax validation and installer dry-runs passed; workflow exit
code: **0**. Run:
https://github.com/sunxsaturn/Ouroboros/actions/runs/46324016516.

The scenarios use disposable temporary homes and do not touch the live desktop
or /mnt/storage. No privileged apply operation was run. M3 remains open.


## Alpha.53 — distinguish an unpublished from an uncertainly published journal

Restore-journal publication uses an atomic rename followed by a backup-root
directory fsync. If that final sync fails, the journal already exists in the
current filesystem namespace, but its crash durability is unconfirmed. The
restore command now reports this precise state, explicitly confirms that the
configuration replacement has not begun, and preserves the journal for
read-only inspection instead of reporting an ordinary pre-replacement failure.

A subprocess integration drill injects failure on the journal-publication
sync (after the pre-restore safety snapshot has completed). It verifies that
the original configuration remains unchanged, the mode-0600 journal remains
present, a separate status process validates and classifies it, and another
restore attempt fails closed.

### Alpha.53 CI validation — passed

The exact alpha.53 test commit ran on the registered self-hosted runner
arch-desktop-primary. **All 119 tests passed**, including the new journal
publication-sync uncertainty drill. Manifest/safety validation, audio
preflight, shell syntax and installer dry-runs passed; workflow exit code: 0.
Run: https://github.com/sunxsaturn/Ouroboros/actions/runs/46324185356.

The injected sync failure is not a physical power-loss or storage-device test.
All integration scenarios remain isolated to disposable temporary homes.
M3 remains open.


## Alpha.54 — distinguish journal unlink from durable journal cleanup

The restore-journal cleanup boundary now reports the exact state when unlink
succeeds but the backup-root directory fsync fails. The journal is absent from
the current filesystem namespace, while persistence of that absence is
unconfirmed and the entry may reappear after a crash. Restore diagnostics no
longer imply that the journal was retained in this case. The same distinction
is applied when cleanup follows a completed rollback or a pre-replacement
failure.

A subprocess integration drill injects failure specifically on the third
backup-root sync: after the safety snapshot and pending-journal publication,
when cleanup unlinks the journal after the destination file and its parent
directory have been synced. It verifies the restored configuration bytes, the
currently absent journal, and the read-only status result. This is fault
injection, not a physical power-loss or storage-device test. A status result
describes the current namespace; it cannot prove that an unsynced unlink will
survive a crash.


## Alpha.56 — real-host, non-destructive acceptance

A dedicated, narrowly triggered self-hosted workflow validates the real Arch user's
allowlisted `~/.config/hypr/hyprland.lua`. It first requires a clean read-only
restore-journal status, then creates and verifies one private snapshot under the
user's backup directory. It checks mode 0700 on the backup directories and mode
0600 on the manifest and payload, executes restore in plan-only mode, and verifies
that the active config bytes, inode, permissions and timestamps remain unchanged.
It checks restore-journal status again after the run.

The workflow never invokes `restore --apply`, sudo, package operations, service
changes, mount operations, reboot, logout, or any access under `/mnt/storage`.
The safety snapshot is intentionally retained. Output is limited to pass/fail
statements and does not print the user's home path, snapshot path, config contents,
or checksums. A failure stops the workflow without attempting repair or recovery.
This is a real-host snapshot/verification and plan-only acceptance, not a live
restore drill or a power-loss test.


## Alpha.57 — read-only diagnostics and package-inventory acceptance

Alpha.57 adds a narrowly scoped real-host acceptance script for the existing
diagnostics collector and Pacman package inventory. It runs both tools as the
normal desktop user, captures diagnostic output in memory, checks the required
report sections and applies the existing redactor a second time to detect any
remaining redactable identifiers. The diagnostic report is neither saved nor
uploaded.

The package inventory is generated only through the existing read-only Pacman
queries (`pacman -Q`, `pacman -Qqe`, and `pacman -Qm`). It is retained as
local metadata under
`~/.local/share/arch-hyprland-desktop/inventories`. The directory is enforced
as mode 0700 and the inventory file as mode 0600. The acceptance validates the
new file's location, permissions, schema, package rows and aggregate counts
without printing package names, versions, paths or report contents.

This acceptance does not install, remove, upgrade or downgrade packages; change
services; inspect disks or mounts; access `/mnt/storage`; or upload data. It
does create one private local inventory record. Best-effort redaction remains
limited and is not a guarantee that arbitrary sensitive text can never appear.
Alpha.57 automated validation passed (**132/132 tests**) and real-host read-only
acceptance passed. The real workstation validated **535 package records**, mode
0700 for the inventory directory and mode 0600 for the retained JSON file.
Diagnostic output remained in memory and was not saved or uploaded. M3 remains open.


## Alpha.58 — project-update transaction journal

Alpha.58 adds a private project-update journal under the user's local application
data directory. It links the pre-change Pacman inventory to a sequence of named
installer stages and atomically records each stage as pending, running, completed
or failed. The journal is stored in a mode-0700 directory with mode-0600 records.
Writes and status reads use descriptor-relative, no-follow file operations; status
rejects symlinked, non-regular, oversized, non-private or duplicate-key records.

The stages are ordered so the Hyprland Lua config deployment is last. That final
stage delegates to the existing config-specific snapshot/rollback transaction.
This is not an atomic transaction for the whole machine: package upgrades,
Flatpak changes, systemd service configuration and allowlisted mount configuration
are not automatically rolled back. A failed or interrupted run remains visible
through `python scripts/maintenance/project-update-transaction.py --status`, which
is read-only and does not attempt recovery.

Alpha.58 automated validation passed: **144/144 tests**, manifest validation passed (33 unique base packages), and shell syntax checks passed. Read-only real-host status acceptance passed on the Arch workstation: `project-update-transaction.py --status` reported no existing project-update journal and made no changes. No live installer `--apply` acceptance is claimed. M3 remains open.


## Alpha.59 — serialized project updates and one-pass M3 host acceptance

The project-update transaction acquires an owner-private advisory lock before
publishing a new journal or starting a phase. A second updater is refused while
the lock is held. The lock is opened without following symlinks, checked as an
owner-owned regular file, restricted to mode 0600, and released automatically
when the process exits. The durable journal remains after process termination.
Automated tests cover lock contention, lock symlink refusal, abrupt process exit
during a simulated base upgrade, read-only status inspection of the surviving
journal, and lock reacquisition after process death.

A final config-deployment failure is explicitly retained as a partial failure in
the project journal. The config-specific transaction remains the only automatic
rollback scope; earlier package, Flatpak, service and mount changes may remain
and must be inspected rather than falsely reported as reverted.

The consolidated read-only desktop acceptance is
`python scripts/ci/host_m3_acceptance.py`. It checks the previously retained
private snapshot and inventory; validates diagnostics and a fresh Pacman inventory
in memory; verifies the snapshot and restore plan-only; checks restore-journal and
project-update status; exercises project-update and config-deployment dry-runs;
and proves the live config and inspected private artifacts remain unchanged.
It creates no snapshot, inventory, or journal and performs no `--apply` action.

Physical CI run 186 passed: **156/156 automated tests**, manifest validation
(33 unique base packages), native-audio preflight, shell syntax validation,
project-update CLI smoke tests in a disposable home, and installer component
dry-runs. Final live-desktop acceptance is the remaining M3 gate. M3 remains open
until that one-pass acceptance completes successfully.

## Owner-operated recovery acceptance — 2026-12-03

The owner confirmed that the backup tool successfully creates a backup and restores a test configuration. This closes the owner-operated configuration backup/restore exercise for the documented allowlisted scope.

**Recovery acceptance boundary:** this does not mean whole-system backup or rollback. Package transactions, Flatpak changes, services, mounts, boot state, system upgrades, arbitrary application data and external volumes remain outside the recovery guarantee. The protected `/mnt/storage` path remains untouched and out of scope.


## Final owner-operated recovery acceptance — 2026-12-03

The owner confirmed that the backup tool creates a configuration backup and successfully restores a test configuration. M3 is accepted for this defined scope. The guarantees and exclusions above remain unchanged: this does not roll back packages, services, mounts, boot state, arbitrary application data, external volumes or a whole operating system. The protected `/mnt/storage` path remains untouched and out of scope.
