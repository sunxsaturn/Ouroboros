# Clean Reinstall Rehearsal — Alpha.71

## Purpose and authorization boundary

The reference workstation has now been reinstalled and the clean-install package/source acceptance passed on 2026-11-30. This runbook is retained as the reproducible procedure for future clean-install rehearsals.

The rehearsal is an **operator-performed OS reinstall**, not an installer feature. The project does not partition, format, select, repair or erase disks. No destructive operation is run automatically by project scripts. Planning this runbook does not itself authorize a disk erase; the owner must perform the operating-system installation deliberately.

The same physical workstation is an acceptable acceptance target after its OS has been freshly installed. The currently working Arch installation and its self-hosted runner will be retired during the reinstall.

## Non-negotiable data and disk boundaries

The currently reported layout is a useful reference, not an instruction to trust device names blindly:

- OS/root was reported on the NVMe drive, with root partition `/dev/nvme0n1p2`.
- The separate Kingston SATA SSD is approximately 960 GB and is used at `/mnt/SSD SATA`, including the wallpaper library.
- `/mnt/storage` is no longer a special protected path. It may be used as a normal filesystem mountpoint when discovered by the installer.

Before installing, identify the NVMe and SATA drives by their **model and capacity** in the live installation environment. Linux device names can change between boots. Do not infer that a device is the OS disk merely because it is named `/dev/nvme0n1` or `/dev/sda`.

**Required protections:**

1. Back up any personal data on the OS disk that must survive. Verify that the backup can actually be read. A clean OS installation can erase the selected OS partitions and the home directory on them.
2. Keep the Kingston SATA data disk intact. Do not repartition, format, repair or initialize it. Disconnecting it during OS installation is an extra safety measure when practical; otherwise, positively identify it by model and capacity and leave every partition unchanged.
3. Preserve the contents of every data disk. Do not format or repair data volumes as part of the OS reinstall. The Ouroboros installer discovers eligible supported filesystems and mounts them below `/mnt`.
4. If the SATA volume must be mounted automatically after installation, record its filesystem UUID and type before reinstalling. When `/mnt/SSD SATA` is currently mounted, this read-only command reports only that mount's backing device identity:

   ```bash
   source="$(findmnt --noheadings --raw --mountpoint "/mnt/SSD SATA" --output SOURCE)" && test -n "$source" && sudo blkid -s UUID -s TYPE "$source"
   ```

   Review filesystem UUIDs and labels with `lsblk -f`. No manual allowlist is required: the installer discovers eligible filesystems attached during installation and creates persistent UUID-based fstab entries.
5. Ensure the official Arch installation media, network access, required login credentials and a recovery path are available before retiring the current installation.
6. Ensure all intended project work is committed to GitHub. GitHub is the project source of truth; uncommitted files and personal application data are not protected by that statement.

Do not proceed to OS installation until the owner is satisfied that required data is backed up and the NVMe OS target is positively identified.

## Stage A — install Arch Linux

1. Use the official Arch Linux installation media and follow the current official installation procedure.
2. Install to the identified NVMe OS target only. Recreate the required UEFI boot and root layout deliberately; do not make changes to the SATA data disk.
3. Configure the normal desktop user, network, UEFI boot, locale and `America/Sao_Paulo` time zone.
4. Boot into the new Arch installation and confirm networking and `sudo` work for the normal user.

This stage installs the operating system only. The repository installer does not replace the Arch OS installation process or configure partitioning and bootloader layout.

## Stage B — install the fixed workstation system

Use the current M5/M6 integration branch for the complete workstation rehearsal. The project installer is run as the normal desktop user, not as root:

```bash
sudo pacman -S --needed extra/git core/python && git clone --depth=1 --branch m5/unified-appearance-audio-alpha.74 https://github.com/sunxsaturn/ouroboros.git "$HOME/Ouroboros" && cd "$HOME/Ouroboros" && python scripts/ci/validate_manifest.py && bash install.sh --dry-run
```

Review the plan. Then, as a separate deliberate action:

```bash
bash install.sh --apply
```

The apply operation upgrades Arch and installs the fixed desktop baseline and all 16 declared application records (12 official native packages and 4 Flathub fallbacks), configures the declared services, and deploys the project-managed Hyprland configuration. It requires explicit confirmation. It does not partition, format or repair disks. It automatically mounts eligible supported data filesystems detected during installation, including a volume assigned to `/mnt/storage`.

Do not run the apply command on the old installation to simulate a fresh install. Run it only after Stage A has completed successfully.

## Stage C — package and automated acceptance

After the new system boots into the desktop, run this from the cloned repository as the normal non-root desktop user:

```bash
python scripts/ci/validate_manifest.py && python -m unittest discover -s tests -v && bash -n install.sh scripts/install/*.sh && python scripts/ci/host_m1_complete_acceptance.py
```

The final checker is read-only. It must confirm:

- every declared base package is installed and not classified as foreign;
- only official Pacman repositories `core`, `extra` and `multilib` are enabled;
- all 12 native application packages are installed from their declared official repositories;
- all 4 Flatpak applications are installed system-wide from the canonical Flathub remote;
- all 16 application records are represented by the fixed manifest;
- base, application and unified-installer dry-runs remain plan-only.

A passing unit suite or package-source checker does not prove that graphical applications launch or that all hardware works.

## Stage D — physical runtime acceptance

Complete the application-by-application checklist in [M1/M1.1 Complete-Install Acceptance](m1-complete-install-acceptance.md). Open each application in the graphical session and record the result and date. Do not place passwords, QR codes, tokens, account identifiers or private library paths in the evidence.

Also reconfirm the physical workstation essentials after the OS reinstall: Hyprland session, 2560×1440 at 155 Hz on the intended display, US International dead keys, H510-PRO playback and microphone capture, PipeWire/WirePlumber, Ethernet, AMD Vulkan/VA-API and manual `hyprlock`. Automatic idle locking/screen blanking remains excluded; do not install or enable `hypridle`.

The external-device Wake-on-LAN test and dedicated OpenGL renderer report are still separate M2 gates. Do not trigger a shutdown or sleep transition as part of this rehearsal.

## Self-hosted runner recovery

The existing restricted self-hosted runner is installed on the OS being replaced. It will stop existing when that installation is erased. This is expected; GitHub Actions may show queued jobs until the runner is restored.

After the new desktop has passed the installation and acceptance checks:

1. Register a new self-hosted runner using a fresh, short-lived token from GitHub's repository settings.
2. Recreate the restricted system account and hardened systemd service according to [Runner Security](../runner-security.md).
3. Keep the runner unprivileged, without sudo, interactive-user access, access to physical block devices or access to `/mnt/storage`.
4. Verify the expected labels and execute a fresh Physical CI run before relying on the runner again.

Never save a registration token in the repository, acceptance report, shell history or chat. Do not restore old runner credentials from the previous installation.

## Exit criteria

Stage C passed on 2026-11-30: the new physical installation passed the read-only 40-package/15-application checker. Stage D application runtime acceptance remains open. The old live-host CI results remain evidence about the former installation, not the newly installed OS.

M2 hardware checks must be reviewed after reinstall; the existing physical hardware evidence does not automatically prove that the newly installed system has the same services and settings. Eligible data filesystems are mounted persistently below `/mnt`; historical path-specific exclusions have been retired.
