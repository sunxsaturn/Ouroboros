# Arch Installation Strategy

## Why a two-stage installer

The base operating system and the desktop configuration have different risk profiles. The official Arch installation process handles partitioning, filesystems, bootloader and base-system setup. This project then manages a small, repeatable post-install package baseline and user configuration. It does not attempt automatic disk selection.

## Stage A — OS installation

1. Download the official Arch ISO and verify its published signature/checksum.
2. First exercise the full process in a disposable QEMU/KVM VM with a newly created qcow2 virtual disk.
3. Use `archinstall` interactively in the VM. Do not import a physical-device configuration file from a previous machine.
4. Select UEFI, the intended bootloader, locale, time zone, user and network settings explicitly.
5. Keep the installation target limited to the disposable virtual disk. Do not pass through or select workstation disks.

For the real workstation, the same guided process must stop at the disk selection stage until a separate, explicit storage plan has been reviewed. The current Debian installation is not changed by this repository.

## Stage B — project baseline

From the repository root on the newly installed Arch system:

```bash
python scripts/ci/validate_manifest.py
bash scripts/install/install-base.sh --dry-run
sudo bash scripts/install/install-base.sh --apply
```

The `--apply` path installs only packages in `manifests/base.txt` using the normal interactive pacman transaction. It does not enable services, edit boot settings, create users, write `/etc/fstab`, mount drives, format filesystems, or touch `/mnt/storage`. Service enablement and configuration deployment are separate, future changes gated by VM tests.

## Desktop validation

The supplied Hyprland files are minimal examples, not yet auto-deployed. Confirm `hyprctl monitors all` on the target machine before setting an explicit output name and mode. The default monitor stanza uses the display's preferred mode and avoids guessing a connector.

The US International dead-key mapping is represented as `kb_layout = us` and `kb_variant = intl`; validate the actual physical keyboard after login.
