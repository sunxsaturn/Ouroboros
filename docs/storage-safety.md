# Storage Safety Policy

## Protected path

`/mnt/storage` is an immutable project boundary. No project script may create, delete, rename, chmod, chown, mount over, unmount, format, repair, inspect, or otherwise access this path or its contents. Do not use it as a workspace, backup target, runner workspace, cache, or image directory.

## Inventory and explicit authorization

`scripts/host/collect-baseline.sh` uses read-only inventory commands and does not need root. It reports block-device names, sizes, filesystems, UUIDs and mountpoints so a storage plan can use stable identifiers. Review the output locally before adding a device to the allowlist.

## Persistent data-disk mounting

The installer reads only `manifests/storage-mounts.tsv`. Each row must explicitly specify a filesystem UUID, an absolute mount target beneath `/mnt` (never `/mnt/storage` or a descendant), filesystem type and mount options.

- Root and boot filesystems are left to the operating-system installation.
- Unknown or unlisted devices are never discovered and mounted automatically.
- UUIDs are used instead of unstable `/dev/sdX` names.
- The installer checks that the UUID exists and the filesystem type matches the allowlist.
- Duplicate UUIDs, duplicate targets, conflicting existing fstab entries and symlink mount targets are rejected.
- The installer backs up `/etc/fstab` before adding an entry, validates the complete table with `findmnt --verify`, reloads systemd's generated mount units and mounts the target.
- `nofail` and a bounded device timeout keep a missing secondary data disk from blocking boot.
- No partitioning, formatting, filesystem repair, ownership change or permission change is performed.

The reference workstation allowlist contains the Kingston SA400S37960G data partition at `/mnt/SSD SATA`. Its UUID is a machine-specific identifier; another machine must inventory and explicitly authorize its own data disks before adding them to the manifest.

The installer has a plan-only mode. A physical reboot is not part of installation and is never initiated automatically.
