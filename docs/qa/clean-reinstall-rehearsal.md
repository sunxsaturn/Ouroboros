# Clean Reinstall Rehearsal — Ouroboros 1.1.6

## Purpose and authorization boundary

This runbook is the current procedure for reinstalling Arch Linux and then deploying Ouroboros from the supported `main` branch. It distinguishes automated clean-Arch validation from checks that only the owner's physical desktop can prove.

The rehearsal is an **operator-performed OS reinstall**, not an installer feature. The project does not partition, format, select, repair or erase disks. No destructive operation is run automatically by project scripts. Planning this runbook does not itself authorize a disk erase; the owner must perform the operating-system installation deliberately.

The same physical workstation is an acceptable acceptance target after its OS has been freshly installed. The currently working Arch installation and its self-hosted runner will be retired during the reinstall.

## Non-negotiable data and disk boundaries

The currently reported layout is a useful reference, not an instruction to trust device names blindly:

- OS/root was reported on the NVMe drive, with root partition `/dev/nvme0n1p2`.
- The separate Kingston SA400 SATA SSD is approximately 960 GB and holds the wallpaper library. Its device model is explicitly excluded from Ouroboros automatic disk management.
- `/mnt/storage` is a protected path. Ouroboros must never create, select, cover or use it as an automatic mountpoint.
- The Kingston SA400 must not be partitioned, formatted, repaired, resized, initialized, or automatically managed by Ouroboros. Its existing filesystem and data remain outside the installer's storage transaction.

Before installing, identify the NVMe and SATA drives by their **model and capacity** in the live installation environment. Linux device names can change between boots. Do not infer that a device is the OS disk merely because it is named `/dev/nvme0n1` or `/dev/sda`.

**Required protections:**

1. Back up any personal data on the OS disk that must survive. Verify that the backup can actually be read. A clean OS installation can erase the selected OS partitions and the home directory on them.
2. Keep the Kingston SA400 SATA data disk intact. Do not repartition, format, repair, resize, initialize or allow any installer to modify it. Disconnect it during OS installation when practical; otherwise, positively identify it by model and capacity and leave every partition unchanged.
3. Preserve the contents of every data disk. Do not format or repair data volumes as part of the OS reinstall. Ouroboros automatically mounts only eligible, unprotected filesystems below `/mnt`; the Kingston SA400 is intentionally excluded from that automatic mounting and storage management.
4. Record the data disk's model, capacity, filesystem, label and UUID before reinstalling. This read-only inventory identifies the SATA disk without relying on device names:

   ```bash
   lsblk -o NAME,MODEL,SIZE,FSTYPE,LABEL,UUID,MOUNTPOINTS
   ```

   Preserve its existing filesystem and label. The installer deliberately skips the Kingston SA400 by model, so reconnecting it does **not** cause Ouroboros to create or modify an fstab entry for that disk. When the wallpaper library must be available after a fresh OS install, restore a separately maintained, UUID-based mount entry for this disk in the new Arch system's `/etc/fstab`, using its existing filesystem type and a mountpoint such as `/mnt/SSD-SATA`. Use filesystem-appropriate options, include `nofail`, and set the filesystem-check pass field to `0`; do not format, repair or otherwise alter the filesystem. Verify the entry and mount read-only before relying on the library. If you do not restore a mount entry, the disk remains untouched and the Wallpapers app can use another local folder.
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

Use only the supported `main` branch. Do not use an old Alpha/M5/M6 development branch. Run the installer as the normal desktop user, never as root. A minimal Arch installation may not include `curl`; install this one prerequisite from the official repositories first:

```bash
sudo pacman -S --needed curl
```

The bootstrap installer obtains Git and Python itself when they are missing. Reconnect the intact SATA drive before the preflight so it can be detected.

First run the complete, non-destructive preflight:

```bash
curl --fail --location --show-error --connect-timeout 10 --max-time 60 https://raw.githubusercontent.com/sunxsaturn/ouroboros/main/install.sh | bash -s -- --dry-run
```

Read the summary. It must state that it will not partition, format or repair disks, and the preflight must finish successfully. Then start the actual installation as a separate, deliberate action:

```bash
curl --fail --location --show-error --connect-timeout 10 --max-time 60 https://raw.githubusercontent.com/sunxsaturn/ouroboros/main/install.sh | bash
```

The installer repeats all preflight checks, displays the complete change plan and proceeds automatically without an additional confirmation prompt. Starting the apply command is the operator's explicit approval. Do not interrupt a running package transaction. Keep the machine connected to reliable power and the internet.

Ouroboros 1.1.6 upgrades Arch and installs the fixed desktop baseline and all 16 declared application records (12 official native packages and 4 Flathub fallbacks), configures the declared services, and deploys the project-managed Hyprland configuration. It does not partition, format, repair or resize disks. It automatically mounts only eligible, unprotected supported data filesystems. It never uses `/mnt/storage` as an automatic mountpoint and skips Kingston SA400 devices entirely; the latter must be mounted separately through an owner-maintained fstab entry if its wallpaper library is needed after a fresh OS installation.

Do not run the apply command on the old installation to simulate a fresh install. Run it only after Stage A has completed successfully.

## Stage C — package and automated acceptance

After the new system boots into Hyprland, clone the current `main` branch if you do not already have a local project checkout:

```bash
git clone --depth 1 --branch main https://github.com/sunxsaturn/ouroboros.git "$HOME/Ouroboros"
cd "$HOME/Ouroboros"
```

Then run the read-only package/source acceptance:

```bash
python scripts/ci/validate_manifest.py && python -m unittest discover -s tests -v && bash -n install.sh scripts/install/*.sh && python scripts/ci/host_m1_complete_acceptance.py
```

The full test suite is also run automatically by Portable Arch CI on every pull request and push to `main`. A passing CI run validates the code and dry-run paths; it does not replace the live checks below.

The final checker is read-only. It must confirm:

- every declared base package is installed and not classified as foreign;
- only official Pacman repositories `core`, `extra` and `multilib` are enabled;
- all 12 native application packages are installed from their declared official repositories;
- all 4 Flatpak applications are installed system-wide from the canonical Flathub remote;
- all 16 application records are represented by the fixed manifest;
- base, application and unified-installer dry-runs remain plan-only.

A passing unit suite or package-source checker does not prove that graphical applications launch or that all hardware works.

## Stage D — physical runtime and startup acceptance

Run these checks after the first reboot, from the normal user's terminal inside the Hyprland session:

```bash
for unit in graphical-session.target arch-hyprland-waybar.service arch-hyprland-awww.service arch-hyprland-wallpaper.timer pipewire.service wireplumber.service; do
    if systemctl --user is-active --quiet "$unit"; then
        printf 'PASS: %s is active\\n' "$unit"
    else
        printf 'FAIL: %s is not active\\n' "$unit"
        exit 1
    fi
done
```

Every listed unit must pass. The wallpaper restore unit is a one-shot unit and may correctly show `inactive` after completion; verify that it is enabled rather than expecting it to remain active:

```bash
for unit in arch-hyprland-waybar.service arch-hyprland-wallpaper-restore.service; do
    if systemctl --user is-enabled --quiet "$unit"; then
        printf 'PASS: %s is enabled\\n' "$unit"
    else
        printf 'FAIL: %s is not enabled\\n' "$unit"
        exit 1
    fi
done
```

Then confirm the actual desktop behavior: Waybar is visible; the current image from `/mnt/SSD SATA/Wallpapers Sun` is displayed; the Wallpapers app shows the correct folder and an active 15-minute random rotation; and the configured autostart applications launch. Allow one full 15-minute interval and confirm the wallpaper and accent palette change together. A service state alone does not prove visible rendering.

If Waybar or the wallpaper is missing, inspect `~/.local/state/ouroboros/session-startup.log` first. The log records whether the SSD library was found and whether Waybar started under systemd or needed its fallback. Do not repeatedly launch duplicate Waybar or wallpaper processes.

Run the same read-only physical runtime acceptance locally from the checkout, as the normal desktop user inside Hyprland. A self-hosted runner is not required for this local check:

```bash
python scripts/ci/host_runtime_acceptance.py
```

It verifies the live Hyprland session, supervised Waybar, monitor visibility, PipeWire/WirePlumber, managed Zsh and saved wallpaper state. The **Wallpapers → Live-session acceptance → Run live checks** report is the desktop-side check for the active image, matching palette and supported consumers.

Complete the application-by-application checklist in [M1/M1.1 Complete-Install Acceptance](m1-complete-install-acceptance.md). Open each application in the graphical session and record the result and date. Do not place passwords, QR codes, tokens, account identifiers or private library paths in the evidence.

Also reconfirm the physical workstation essentials after the OS reinstall: Hyprland session, 2560×1440 at 155 Hz on the intended display, US International dead keys, H510-PRO playback and microphone capture, PipeWire/WirePlumber, Ethernet, AMD Vulkan/VA-API and manual `hyprlock`. Automatic idle locking/screen blanking remains excluded; do not install or enable `hypridle`.

The external-device Wake-on-LAN test and dedicated OpenGL renderer report are still separate M2 gates. Do not trigger a shutdown or sleep transition as part of this rehearsal.

## Self-hosted runner recovery

The restricted self-hosted runner belongs to the OS being replaced. It will stop existing when that installation is erased. This is expected; GitHub Actions may show queued jobs until the runner is registered again on the new installation.

After Stage C and the first Stage D live-session checks pass, register a new runner. It is an optional CI service, separate from the desktop installer:

1. Register a new self-hosted runner using a fresh, short-lived token from GitHub's repository settings.
2. From the new Hyprland session, run the current runner bootstrap below as the normal desktop user (never with `sudo`):

   ```bash
   curl --fail --location --show-error --connect-timeout 10 --max-time 60 https://raw.githubusercontent.com/sunxsaturn/ouroboros/main/scripts/runner/setup-arch-runner.sh | bash
   ```

   Complete the GitHub browser-device authentication as `sunxsaturn`. The script downloads the current official runner, verifies its published SHA-256 asset digest, registers the machine and installs its restricted user service. It requires the session's graphical-session target and the repository runner-registration permission. Do not store or paste a registration token.
3. Verify `systemctl --user status ouroboros-github-runner.service --no-pager -l` and confirm the runner appears online in Repository Settings → Actions → Runners with the `arch-desktop` label.
4. Verify the expected labels and execute a fresh Physical CI run. It should consume the queued main-branch job and report the live runtime result; do not treat a runner that merely appears online as proof of a passing desktop check.

Never save a registration token in the repository, acceptance report, shell history or chat. Do not restore old runner credentials from the previous installation.

## Exit criteria

The current code-level Portable Arch CI and clean-install dry-run results are tracked in GitHub Actions. Do not treat them as evidence about a future reinstalled OS; Stage C and Stage D must be completed again on that installation. Record the date and actual output before marking them passed.

M2 hardware checks must be reviewed after reinstall; the existing physical hardware evidence does not automatically prove that the newly installed system has the same services and settings. Eligible data filesystems are mounted persistently below `/mnt`; historical path-specific exclusions have been retired.
