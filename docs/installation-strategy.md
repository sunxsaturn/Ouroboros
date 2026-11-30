# Arch Installation Strategy

## Why a staged installer

The base operating system, package baseline and user desktop configuration have different risk profiles. The official Arch installation process handles partitioning, filesystems, bootloader and base-system setup. This project manages a repeatable post-install package baseline and the project's user configuration. It does not attempt automatic disk selection.

## Stage A — physical OS installation

1. Download the official Arch ISO and verify its published signature and checksum.
2. Review the target device, partition layout, filesystem plan and recovery path before installation.
3. Use the official guided Arch installation workflow on the explicitly selected target.
4. Select UEFI, the intended bootloader, locale, time zone, user and network settings deliberately.
5. Do not pass through, discover or guess workstation disks from project scripts.

This is a physical-workstation project. VM smoke-test reports are retained only as historical context; they are not an acceptance gate or a substitute for physical validation.

## Stage B — project package baseline

From the repository root on the newly installed Arch system:

```bash
python scripts/ci/validate_manifest.py
bash scripts/install/install-base.sh --dry-run
sudo bash scripts/install/install-base.sh --apply
```

The `--apply` path installs only packages in `manifests/base.txt` using the normal interactive Pacman transaction. It does not enable services, edit boot settings, create users, write `/etc/fstab`, mount drives, format filesystems, or touch `/mnt/storage`.

## Stage C — deploy the Hyprland user configuration

Run as the normal desktop user, never with `sudo`:

```bash
bash scripts/install/deploy-hyprland-config.sh --dry-run
bash scripts/install/deploy-hyprland-config.sh --apply
```

The deployment helper defaults to plan-only mode. Applying it is restricted to Arch Linux with the Hyprland package already installed. It writes only `~/.config/hypr/hyprland.lua` (or the equivalent XDG config path), creates a timestamped backup before replacing an existing regular file, uses a temporary file followed by an atomic rename, rejects symlink destinations, and refuses any destination resolving under `/mnt/storage`. It does not enable services, change boot settings, or reload the graphical session.

After applying, reload from the active Hyprland session with `hyprctl reload`, or log out and back in. If needed, restore the previous config by copying the printed backup path back to `hyprland.lua`.

## Desktop validation

The sole deployed configuration source is `config/hyprland/hyprland.lua`. Its monitor stanza discovers the preferred mode instead of guessing a connector or refresh rate. Confirm `hyprctl monitors all` on the target machine before considering a physical monitor override.

The US International dead-key mapping is represented as `kb_layout = us` and `kb_variant = intl`; validate the actual physical keyboard after login.
