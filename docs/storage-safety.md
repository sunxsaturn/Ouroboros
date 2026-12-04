# Storage Discovery and Automatic Mounting

## Policy

A normal Ouroboros installation discovers eligible local data filesystems attached and visible when the installer runs, but excludes protected user data. The protected list is enforced by the planner and CI: `/mnt/storage`, `/mnt/SSD SATA`, and any block device whose model identifies a Kingston SA400 SSD.

Every detected supported data filesystem is assigned a stable mountpoint below `/mnt`, using a sanitized filesystem label when available and a UUID-derived name otherwise. The installer writes UUID-based entries to `/etc/fstab` with `nofail` and a bounded device timeout, then mounts the volumes immediately. These entries are processed by systemd at subsequent boots.

`/mnt/storage` and `/mnt/SSD SATA` are absolute no-touch paths. The installer does not create mountpoints there, add new fstab entries for them, or mount over them. The Kingston SA400 is excluded by its inherited `lsblk MODEL` value even when its partition is unmounted or has a different filesystem label.

## Eligible volumes

The discovery helper reads the block-device and filesystem inventory from `lsblk`. Supported filesystems are ext2, ext3, ext4, Btrfs, XFS, VFAT/FAT, exFAT, NTFS3, F2FS and JFS.

The installer skips:
- The system root, boot and EFI filesystems already managed by Arch.
- Swap devices and partitions.
- Devices without a recognized filesystem UUID, unformatted partitions, and unsupported filesystem types.
- Locked encrypted containers; an unlocked mapper volume with a supported filesystem can be discovered.
- System-owned filesystems mounted outside `/mnt`. Filesystems auto-mounted by the desktop under `/run/media` or `/media` are still discovered and added to fstab; they are not double-mounted during the current session, and the stable `/mnt` mount takes effect on the next boot.

Removable devices connected during installation are included when they expose a supported filesystem, including devices already auto-mounted by the desktop under `/run/media` or `/media`, except protected paths and devices. A volume already mounted elsewhere by the desktop is left in place for the current session while its persistent `/mnt` entry is prepared for the next boot. Disks connected only after installation are not retroactively added; rerun the installer after connecting them.

## Boot and failure behavior

- UUIDs are used instead of unstable `/dev/sdX` names.
- The fstab proposal is validated with `findmnt --verify` before replacing the existing table.
- A dated copy of `/etc/fstab` is kept before changes.
- `nofail` and `x-systemd.device-timeout=10s` prevent a missing secondary drive from blocking the boot sequence.
- Existing mountpoints are reused when they are direct children of `/mnt`; otherwise the installer allocates a unique label- or UUID-based mountpoint.
- A non-empty directory is never covered by a newly discovered mount. The helper selects another unused mountpoint instead.
- Read-only devices are configured read-only. VFAT, exFAT and NTFS3 receive the current desktop user's UID/GID and conservative file masks.
- Existing fstab entries for the same UUID are reused when their filesystem type and mountpoint are compatible.

## Non-destructive boundary

Automatic mounting is not partitioning, formatting, filesystem repair, or data deletion. Protected user-data paths and the Kingston SA400 are excluded before any mount plan is generated. Ouroboros does not create or resize partitions, run mkfs, repair filesystems, erase files, or overwrite populated mountpoint directories. It only creates empty mount directories, adds validated fstab entries, and asks the kernel to mount recognized filesystems.

The installer never assumes an unformatted disk should be formatted. Such a disk remains untouched and is reported as ineligible.

## Diagnostics

Use `lsblk -f` to review the detected filesystem UUIDs and mountpoints, and `findmnt --verify` to validate the resulting fstab configuration. The installer dry-run shows the volumes and mountpoints it plans to configure without changing anything.
