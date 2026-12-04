# Storage Discovery and Automatic Mounting

## Policy

Ouroboros discovers every eligible supported local data filesystem visible when the installer runs. No disk or filesystem is excluded by manufacturer, model, capacity or label. This includes all supported Kingston SA400 variants.

Each eligible data filesystem receives a stable mountpoint below `/mnt`, using its filesystem label when it can be converted safely to a path and a UUID-derived name otherwise. Spaces in labels are preserved (for example, `SSD SATA` becomes `/mnt/SSD SATA`). The installer writes UUID-based entries to `/etc/fstab` with `nofail` and a bounded device timeout, then mounts the volumes immediately. These entries are processed by systemd at subsequent boots.

The reserved `/mnt/storage` path is not selected or covered by automatic mountpoint allocation.

## Eligible volumes

The discovery helper reads the block-device and filesystem inventory from `lsblk`. Supported filesystems are ext2, ext3, ext4, Btrfs, XFS, VFAT/FAT, exFAT, NTFS3, F2FS and JFS.

The installer skips only:
- The system root, boot and EFI filesystems already managed by Arch.
- Swap devices and partitions.
- Devices without a recognized filesystem UUID, unformatted partitions, and unsupported filesystem types.
- Locked encrypted containers; an unlocked mapper volume with a supported filesystem can be discovered.
- System-owned filesystems mounted outside `/mnt`. Filesystems auto-mounted by the desktop under `/run/media` or `/media` are still discovered and added to fstab; they are not double-mounted during the current session, and the stable `/mnt` mount takes effect on the next boot.
- Any filesystem already mounted at the reserved `/mnt/storage` path.

Removable devices connected during installation are included when they expose a supported filesystem, including devices already auto-mounted by the desktop under `/run/media` or `/media`. A volume already mounted elsewhere by the desktop is left in place for the current session while its persistent `/mnt` entry is prepared for the next boot. Disks connected only after installation are not retroactively added; rerun the installer after connecting them.

## Boot and failure behavior

- UUIDs are used instead of unstable `/dev/sdX` names.
- The fstab proposal is validated with `findmnt --verify` before replacing the existing table.
- A dated copy of `/etc/fstab` is kept before changes.
- Atomic fstab replacement preserves the original file's owner, group and mode; temporary-file permissions are not allowed to make the table unreadable.
- `nofail` and `x-systemd.device-timeout=10s` prevent a missing secondary drive from blocking the boot sequence.
- Existing mountpoints are reused when they are direct children of `/mnt`; otherwise the installer allocates a unique label- or UUID-based mountpoint.
- A non-empty directory is never covered by a newly discovered mount. The helper selects another unused mountpoint instead.
- Read-only devices are configured read-only. VFAT, exFAT and NTFS3 receive the current desktop user's UID/GID and conservative file masks.
- New entries always use filesystem-check pass `0`; no automatic `fsck` is scheduled.
- Existing fstab entries for the same UUID are reused when their filesystem type and mountpoint are compatible.

## Non-destructive boundary

Automatic mounting is not partitioning, formatting, filesystem repair, or data deletion. Ouroboros does not create or resize partitions, run `mkfs`, run `fsck`, repair filesystems, erase files, or overwrite populated mountpoint directories. It creates empty mount directories, adds validated fstab entries for eligible devices, and asks the kernel to mount recognized filesystems.

The installer never assumes an unformatted disk should be formatted. Such a disk remains untouched and is reported as ineligible.

## Diagnostics

Use `lsblk -f` to review detected filesystem UUIDs and mountpoints, and `findmnt --verify` to validate the resulting fstab configuration. The installer dry-run shows the volumes and mountpoints it plans to configure without changing anything.
