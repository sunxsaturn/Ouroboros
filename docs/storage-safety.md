# Storage Safety Policy

## Protected path

`/mnt/storage` is an immutable project boundary. No project script may create, delete, rename, chmod, chown, mount over, unmount, format, repair, inspect, or otherwise access this path or its contents. Do not use it as a workspace, backup target, runner workspace, cache, or image directory.

## Inventory and explicit authorization

`scripts/host/collect-baseline.sh` uses read-only inventory commands and does not need root. It reports block-device names, sizes, filesystems, UUIDs and mountpoints so a storage plan can use stable identifiers. Review the output locally before adding a device to the allowlist.

## Persistent data-disk mounting

The installer reads only `manifests/storage-mounts.local.tsv`. Each row must explicitly specify a filesystem UUID, an absolute mount target beneath `/mnt` (never `/mnt/storage` or a descendant), filesystem type and mount options.

- Root and boot filesystems are left to the operating-system installation.
- Unknown or unlisted devices are never discovered and mounted automatically.
- UUIDs are used instead of unstable `/dev/sdX` names.
- The installer checks that the UUID exists and the filesystem type matches the allowlist.
- Duplicate UUIDs, duplicate targets, conflicting existing fstab entries and symlink mount targets are rejected.
- Mount targets must be direct children of `/mnt`; nested paths and `/mnt/storage` are rejected.
- A target must be an empty directory when it is not already mounted, preventing existing files from being hidden under a new mount.
- The new fstab table is built in a temporary file and validated with `findmnt --verify` before replacing `/etc/fstab`; a uniquely named backup is retained.
- An already-mounted target is accepted only when it resolves to the allowlisted block device.
- `nofail` and a bounded device timeout keep a missing secondary data disk from blocking boot.
- No partitioning, formatting, filesystem repair, ownership change or permission change is performed.

Machine-specific UUIDs and mount targets must remain local and must never be committed to this public repository. Copy `manifests/storage-mounts.tsv.example` to the ignored `manifests/storage-mounts.local.tsv`, then replace the example UUID and target with values verified locally. The public example contains only a deliberately non-existent placeholder. CI uses a separate synthetic allowlist in a disposable temporary directory. Dry-run output withholds UUIDs and mount paths.

The installer has a plan-only mode. A physical reboot is not part of installation and is never initiated automatically.


## Public repository privacy correction (alpha.55)

The former tracked storage allowlist contained a machine-specific filesystem UUID and mount path. It has been removed from the current branch tree. Machine-local values now belong only in the ignored `manifests/storage-mounts.local.tsv`. The installer treats a missing local allowlist as a safe no-op. CI exercises the parser using synthetic values in a disposable directory, and dry-run output never prints UUIDs, mount paths or mount options. Removing the file from the current tree does not erase prior Git history; the old identifier should be considered publicly disclosed.


## Machine-local mount-manifest field validation

The storage installer accepts a deliberately conservative allowlist before constructing an fstab entry:

- Filesystem type must be one of the supported kernel filesystems: `ext2`, `ext3`, `ext4`, `btrfs`, `xfs`, `vfat`, `exfat`, `ntfs3`, `f2fs` or `jfs`. External mount helpers and arbitrary filesystem types are not accepted.
- Mount options are limited to 256 characters and 32 comma-separated tokens. Generic VFS and systemd timeout flags are checked separately from filesystem-specific options: ownership/mask flags are limited to VFAT/exFAT/NTFS3, `shortname`, `utf8` and `flush` to VFAT, `windows_names` to NTFS3, and subvolume/compression flags to Btrfs. Unsupported cross-filesystem combinations and contradictory flags are refused.
- Duplicate options and unrecognized options are rejected. In particular, user-controlled mount-helper modes such as `user`, `users`, `bind`, `rbind`, `loop`, and arbitrary `x-systemd.*` dependencies are not accepted.
- Whitespace, tabs, line breaks, comment markers, backslashes, slashes and shell metacharacters are rejected in both fields.

This grammar is intentionally narrower than the full fstab/mount option grammar. Add an option only after reviewing the specific need and extending the validator and regression tests. The installer still uses a machine-local UUID allowlist, verifies the actual filesystem type, validates the final fstab with `findmnt`, and keeps the protected `/mnt/storage` path out of scope.
