# M3 — Backup, Recovery, Rollback and Diagnostics

**Implementation state:** Initial safe backup/restore foundation implemented. M3 is not complete.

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

1. Expand the backup manifest only after each additional path has a documented owner, sensitivity classification, restore semantics and tests.
2. Add package inventory capture as metadata, without automatically reinstalling or downgrading packages.
3. Add transaction records for project-managed installer changes, with pre-change snapshots and explicit rollback plans.
4. Add a reproducible restore drill using temporary test homes, including interrupted-write and symlink adversarial cases.
5. Add diagnostics that collect only allowlisted, non-secret state and redact host-specific identifiers before any CI artifact upload.
6. Define a tested recovery workflow for a failed project update. Do not use broad filesystem rollback or automatic package downgrades.

## Completion gate

M3 remains open until backup integrity, restore drills, rollback after a simulated failed project update, recovery documentation and diagnostics redaction are all tested. A passing unit-test run validates the implementation, not a real-world recovery claim.

## Recovery hardening increment (alpha.16)

The restore path now rejects group/world-writable or executable config modes, and snapshot creation refuses a source file with unsafe permissions. After atomic replacement, the containing directory is fsynced to improve rename durability. Tests exercise malicious manifest permission metadata and unsafe source permissions. This improves crash safety but does not replace a full power-loss recovery drill.
