# Storage Discovery and Automatic Mounting

## Policy

A normal Ouroboros installation automatically discovers eligible, unprotected local data filesystems attached and visible when the installer runs. Protected locations and devices are deliberately excluded.

Every eligible unprotected supported data filesystem is assigned a stable mountpoint below `/mnt`, using a sanitized filesystem label when available and a UUID-derived name otherwise. The installer writes UUID-based entries to `/etc/fstab` with `nofail` and a bounded device timeout, then mounts the volumes immediately. These entries are processed by systemd at subsequent boots.

**Never-managed storage boundaries:**
- `/mnt/storage` is reserved and is never created, selected, covered or used as an automatic mountpoint.
- Kingston SA400 SSD devices remain protected from partitioning, formatting, repair, resizing, initialization and filesystem-content changes. One exact owner-approved tuple—model `KINGSTON SA400S37960G`, label `SSD SATA`, filesystem `ext4`—is authorized for UUID-based mounting at `/mnt/SSD SATA` only. Other SA400 variants remain excluded.
- The approved exception changes only the new OS's `/etc/fstab` and mount table. It never writes to the filesystem contents.
- Automatic fstab entries use filesystem-check pass `0`; Ouroboros never schedules boot-time filesystem checks or repairs for discovered data volumes.

## Eligible volumes

The discovery helper reads the block-device and filesystem inventory from `lsblk`. Supported filesystems are ext2, ext3, ext4, Btrfs, XFS, VFAT/FAT, exFAT, NTFS3, F2FS and JFS.

The installer skips:
- The system root, boot and EFI filesystems already managed by Arch.
- Swap devices and partitions.
- Devices without a recognized filesystem UUID, unformatted partitions, and unsupported filesystem types.
- Locked encrypted containers; an unlocked mapper volume with a supported filesystem can be discovered.
- System-owned filesystems mounted outside `/mnt`. Filesystems auto-mounted by the desktop under `/run/media` or `/media` are still discovered and added to fstab; they are not double-mounted during the current session, and the stable `/mnt` mount takes effect on the next boot.
- Kingston SA400 variants outside the exact owner-approved model/label/ext4 mount tuple, and any filesystem already mounted at the protected `/mnt/storage` path.

Removable devices connected during installation are included when they expose a supported filesystem, including devices already auto-mounted by the desktop under `/run/media` or `/media`. A volume already mounted elsewhere by the desktop is left in place for the current session while its persistent `/mnt` entry is prepared for the next boot. For the exact approved Kingston wallpaper volume, the installer also provides the stable `/mnt/SSD SATA` location when the filesystem is not already mounted at that path. Disks connected only after installation are not retroactively added; rerun the installer after connecting them.

## Boot and failure behavior

- UUIDs are used instead of unstable `/dev/sdX` names.
- The fstab proposal is validated with `findmnt --verify` before replacing the existing table.
- A dated copy of `/etc/fstab` is kept before changes.
- `nofail` and `x-systemd.device-timeout=10s` prevent a missing secondary drive from blocking the boot sequence.
- Existing mountpoints are reused when they are direct children of `/mnt`; otherwise the installer allocates a unique label- or UUID-based mountpoint.
- A non-empty directory is never covered by a newly discovered mount. The helper selects another unused mountpoint instead.
- Read-only devices are configured read-only. VFAT, exFAT and NTFS3 receive the current desktop user's UID/GID and conservative file masks.
- New entries always use filesystem-check pass `0`; no automatic `fsck` is scheduled.
- Existing fstab entries for the same UUID are reused when their filesystem type and mountpoint are compatible.

## Non-destructive boundary

Automatic mounting is not partitioning, formatting, filesystem repair, or data deletion. Ouroboros does not create or resize partitions, run mkfs, run fsck, repair filesystems, erase files, or overwrite populated mountpoint directories. It only creates empty mount directories, adds validated fstab entries for eligible devices and the exact approved owner mount, and asks the kernel to mount recognized filesystems.

The installer never assumes an unformatted disk should be formatted. Such a disk remains untouched and is reported as ineligible.

## Diagnostics

Use `lsblk -f` to review the detected filesystem UUIDs and mountpoints, and `findmnt --verify` to validate the resulting fstab configuration. The installer dry-run shows the volumes and mountpoints it plans to configure without changing anything.
