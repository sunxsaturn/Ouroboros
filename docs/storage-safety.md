# Storage Safety Policy

## Protected path

`/mnt/storage` is an immutable project boundary. No project script may create, delete, rename, chmod, chown, mount over, unmount, format, repair, or otherwise alter this path or its contents. Do not use it as a workspace, backup target, runner workspace, cache, or VM image directory.

## Inventory first

`scripts/host/collect-baseline.sh` uses read-only inventory commands and does not need root. It reports block-device names, sizes, filesystems, UUIDs and mountpoints so a future storage plan can use stable identifiers. Review the output locally before sharing it.

## Future mount implementation requirements

- Use filesystem UUIDs or PARTUUIDs, never `/dev/sdX` ordering.
- Match each requested mount to a confirmed device and filesystem.
- Never infer mount targets from labels alone.
- Protect `/mnt/storage` at the code level, including against bind mounts and symlinks.
- Use `nofail` and a bounded device timeout where boot resilience requires it.
- Back up `/etc/fstab` before changes; validate with `findmnt --verify` before reboot.
- Do not change mount options, filesystem labels, ownership or permissions without explicit authorization.
- Test missing-disk, delayed-disk, duplicate-UUID and rollback cases in a disposable VM.

No mount automation is included in M0.
