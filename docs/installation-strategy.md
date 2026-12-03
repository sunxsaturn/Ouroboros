# Arch Installation Strategy

> **Supported user workflow:** use the complete one-command [`install.sh` workflow](installation.md). The staged commands below explain the lower-level architecture and are not the normal clean-workstation installation path.

## Why a staged installer

The base operating system, package baseline and user desktop configuration have different risk profiles. The official Arch installation process handles partitioning, filesystems, bootloader and base-system setup. This project manages a repeatable post-install package baseline and the project's user configuration. It does not attempt automatic disk selection.

## Stage A — physical OS installation

1. Download the official Arch ISO and verify its published signature and checksum.
2. Review the target device, partition layout, filesystem plan and recovery path before installation.
3. Use the official guided Arch installation workflow on the explicitly selected target.
4. Select UEFI, the intended bootloader, locale, time zone, user and network settings deliberately.
5. Do not pass through, discover or guess workstation disks from project scripts.

This is a physical-workstation project. VM smoke-test reports are retained only as historical context; they are not an acceptance gate or a substitute for physical validation.

The reference workstation may itself be used for the clean-install rehearsal after an owner-performed OS reinstall. Follow [Clean Reinstall Rehearsal](qa/clean-reinstall-rehearsal.md) before making any partition changes. Back up required data, identify the NVMe OS target by model and capacity, and preserve every data disk that must retain its contents. The unified installer will discover eligible supported filesystems and mount them below `/mnt`. Reinstalling the OS retires the current self-hosted runner until it is safely re-registered.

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

The deployment helper defaults to plan-only mode. Applying it is restricted to Arch Linux with the Hyprland package already installed. It writes only `~/.config/hypr/hyprland.lua` (or the equivalent XDG config path), creates a timestamped backup before replacing an existing regular file, uses a temporary file followed by an atomic rename, rejects symlink destinations, and does not impose a special exclusion for `/mnt/storage`. It does not enable services, change boot settings, or reload the graphical session.

After applying, reload from the active Hyprland session with `hyprctl reload`, or log out and back in. If needed, restore the previous config by copying the printed backup path back to `hyprland.lua`.

## Desktop validation

The sole deployed configuration source is `config/hyprland/hyprland.lua`. It explicitly targets the reference workstation's DP-2 output at 2560×1440 and 155 Hz. This is a machine-specific setting, not runtime discovery or a portable default. Before applying the config, verify that `hyprctl monitors all` reports DP-2 and that the display advertises the target mode. Do not generalize the setting to another monitor or connector without checking that hardware first.

The US International dead-key mapping is represented as `kb_layout = us` and `kb_variant = intl`; validate the actual physical keyboard after login.
