# Disposable Arch VM — Historical Graphical Smoke Test

> **Historical, non-gating record (2026-11-28 to 2026-11-29).** This VM smoke test documents earlier exploratory work only. The project acceptance policy is now physical-workstation-only: VM, nested-compositor and virtual-hardware results do not satisfy M1/M2 or release gates. Do not use this report as evidence of current installer readiness or physical hardware compatibility. The credential-security warning below remains applicable to any archived guest image until the referenced GitHub CLI authorization and stored guest credential have been revoked/removed.

**Date:** 2026-11-28 (local workstation date)  
**Result:** Initial install and basic graphical smoke test passed. M1 remains in progress.

## Test environment

- QEMU/KVM domain: `arch-desktop-foundation-test`
- Guest hostname: `arch-desktop-test`
- Disposable virtual disk: 80 GiB QCOW2 on the dedicated libvirt test pool
- Guest resources: 6 vCPU, 8 GiB RAM
- Disk layout: 1 GiB EFI System partition and ext4 root partition on guest device `/dev/vda`
- Boot: UEFI with systemd-boot
- Guest GPU: QEMU Virtio 1.0 virtual GPU; this is not the physical RX 6750 XT
- Installed system: Arch Linux, kernel `7.3.6-arch1-1`
- Hyprland: `0.57.2-2`

Only the disposable guest disk was partitioned and formatted during this test. Physical workstation disks and protected storage were not part of the VM installation procedure.

## Passed checks

- Arch installation booted from the virtual disk after the installer ISO was detached from the boot path.
- UEFI and systemd-boot reported the `arch.conf` entry as the active/default boot entry.
- SDDM login to a native Hyprland Wayland session succeeded.
- NetworkManager, SDDM, SSH and systemd-timesyncd were active; `systemctl --failed` reported no failed units at the recorded check.
- Hyprland 0.57.2 was running and exposed its control socket.
- Runtime monitor change to 1920×1080 at 60 Hz was accepted and reported by `hyprctl monitors`. The VM initially presented 1280×800 at approximately 75 Hz.
- `Super+Q` launched Kitty.
- `Super+R` launched Fuzzel after correcting the generated config's launcher target.
- `Super+E` launched Thunar after installing it and correcting the generated config's file-manager target.
- US International dead-key input was verified: apostrophe followed by `e` produced `é`.
- Waybar launched manually, then was configured with the Hyprland `hyprland.start` event. After exiting Hyprland to SDDM and logging into Hyprland again, Waybar appeared automatically.
- PipeWire and WirePlumber were active. Enabling `pipewire-pulse.socket` made `pactl info` report PulseAudio on PipeWire 1.6.12.
- `wpctl status` showed a virtual analog stereo output and input.
- After the automatic-startup login test, `pgrep -cx waybar` reported exactly one Waybar process.
- After re-login, the PipeWire, WirePlumber and `pipewire-pulse` user services all reported `active`.
- No `hypridle`, `swayidle`, `waylock` or `swaylock` process was running, and none of those packages was installed in the VM; no idle lock/screen-blank daemon was configured during this test.
- `Super+2` switched to workspace 2, confirmed through `hyprctl activeworkspace`.
- `Super+Shift+2` moved the Kitty window to workspace 2; the window appeared there.
- `Super+V` toggled Kitty between floating and tiled layouts.
- `Super+C` closed Kitty without ending the Hyprland session.

## Clean repository Lua baseline verification

- Replaced the locally modified generated config with the repository's `config/hyprland/hyprland.lua` baseline, preserving a pre-test backup at `~/.config/hypr/hyprland.lua.before-project-baseline`.
- `hyprctl reload` returned `ok`.
- `hyprctl configerrors` returned no errors.
- `pgrep -cx waybar` reported exactly one process after the reload.
- Clean-baseline interactive test: `Super+Q` launched Kitty.
- Clean-baseline interactive test: `Super+R` launched Fuzzel.
- Clean-baseline interactive test: `Super+E` launched Thunar.
- Clean-baseline interactive test: `Super+V` toggled Thunar between floating and tiled layouts.
- Clean-baseline interactive test: `Super+2` switched to workspace 2.
- Clean-baseline interactive test: `Super+1` returned to workspace 1 and `Super+Shift+2` moved Thunar to workspace 2.
- Clean-baseline interactive test: `Super+C` closed Thunar without ending the Hyprland session.
- Clean-baseline input test: US International dead-key input was confirmed again; apostrophe followed by `e` produced `é`.
- Clean-baseline session test: Hyprland was exited to SDDM using the documented Lua dispatch; after a fresh SDDM login, Waybar appeared automatically.
- Thunar and remaining window/workspace bindings still require interactive confirmation against this clean baseline.

## Limitations and non-passes

- The VM's Virtio GPU did not expose a usable Vulkan device: `vulkaninfo --summary` failed to initialize RADV and reported no valid physical GPU. This is a VM graphics-backend limitation; physical AMD Vulkan remains untested.
- `glxinfo -B` was invoked from a non-graphical SSH environment and could not open a display. OpenGL acceleration was therefore not assessed by that command.
- Bluetooth was inactive in the guest; no virtual Bluetooth adapter was configured.
- The 1920×1080 mode is a VM display test only. The physical 2560×1440@155 Hz target remains unverified.
- The actual workstation RX 6750 XT, audio hardware, network devices, storage mounts and physical keyboard behavior remain outside this VM test.

## Remaining M1 work

- Repeat the complete installation from a second clean disposable VM disk.
- Perform a documented snapshot/restore recovery drill.
- Verify the project installer and deployed Lua configuration from a clean repository checkout.
- Capture package inventory and boot/session logs for both runs.

This report records a first smoke test, not a claim that the installer, recovery tooling, physical hardware integration, or stable release is complete.

## Deployment helper VM verification

- The private GitHub repository was cloned successfully into `~/arch-hyprland-desktop` from the VM using GitHub CLI authentication.
- `deploy-hyprland-config.sh --dry-run` reported plan-only behavior and identified only `~/.config/hypr/hyprland.lua` as the destination.
- `deploy-hyprland-config.sh --apply` completed as the normal VM user, created the timestamped backup `~/.config/hypr/hyprland.lua.backup.20261129-000358`, and installed the repository config at `~/.config/hypr/hyprland.lua`.
- The active Hyprland session reloaded the deployed config successfully; `hyprctl reload` returned `ok`.
- `hyprctl configerrors` returned no errors after deployment.
- `cmp -s` confirmed the deployed `~/.config/hypr/hyprland.lua` is byte-for-byte identical to the repository's `config/hyprland/hyprland.lua`.
- A non-empty timestamped pre-deployment backup was confirmed at `~/.config/hypr/hyprland.lua.backup.20261129-000358`.

- Base-manifest comparison in the installed VM found only `amd-ucode` absent; all other listed base packages were installed. This is an expected VM-specific exception: CPU microcode is managed by the physical host/hypervisor, while `amd-ucode` remains in the manifest for the target bare-metal AMD workstation. It was intentionally not installed into the guest.

- The package baseline installer's `--dry-run` mode was executed from the VM's clean Git clone. It reported `PLAN ONLY`, listed all 31 manifest packages, and explicitly stated that no packages would be installed; no package operation was performed.

## Recovery image verification

- The VM was cleanly shut down before disk inspection and copying.
- The original VM disk was confirmed as a standalone QCOW2 image with `corrupt: false` and no backing file.
- Created an independent QCOW2 recovery copy at `/var/lib/libvirt/images/arch-desktop-tests/recovery/arch-desktop-foundation-test-baseline-20261129.qcow2`; `qemu-img check` reported no errors and `corrupt: false`.
- `qemu-img compare` reported: `Images are identical.`
- The original VM disk was not modified. A boot-from-recovery restore drill remains pending.

## Independent recovery VM boot — 2026-11-29

- Registered a separate persistent libvirt domain, `arch-desktop-recovery-test`, with UUID `3f2532ef-62f9-48d5-8b8e-817b1ff84d96`.
- The recovery domain uses only the writable overlay `/var/lib/libvirt/images/arch-desktop-tests/recovery-test/arch-desktop-recovery-test-overlay.qcow2`, backed by the verified standalone recovery image. It has a separate UEFI NVRAM file, Secure Boot enabled, no network interface, and no host-device passthrough.
- Before boot, the effective libvirt XML and file permissions were verified. The original VM remained shut off. Both the recovery backing image and overlay passed `qemu-img check`; the original disk and recovery image compared identical.
- Booted the recovery VM from the recovery overlay. The user confirmed that UEFI startup reached SDDM and that login successfully opened a Hyprland session.
- In the recovery VM's Hyprland session, the user visually confirmed that `Super+Q` opens Kitty, `Super+R` opens Fuzzel, and `Super+E` opens Thunar. No terminal input was required inside the guest.
- The user visually confirmed that Waybar appeared automatically in the recovery VM after logging into Hyprland.
- Visual note: Waybar autostart is functionally verified, but its current default appearance was judged unattractive by the user. This is not an M1 functional failure; visual styling is explicitly deferred to M6.
- This is a **successful independent recovery boot and session-start milestone**. Waybar, core application, audio, and post-login configuration checks remain pending. The VM remains intentionally offline because a copied GitHub CLI credential must be revoked before any restored copy is network-connected.
- The recovery drill is not yet complete: clean shutdown, post-test backing-image integrity/immutability checks, and full graphical-session checks remain outstanding.

## Recovery drill — completed boot and shutdown validation (2026-11-29)

- The registered recovery VM `arch-desktop-recovery-test` successfully booted from the independent recovery overlay with no network adapter and a separate UEFI NVRAM store.
- The user confirmed that UEFI startup reached SDDM, login launched Hyprland, Waybar appeared automatically, and `Super+Q`, `Super+R`, and `Super+E` opened Kitty, Fuzzel, and Thunar respectively.
- The user noted that Waybar's current appearance is unattractive. This is recorded as deferred M6 visual refinement, not an M1 functional failure.
- The recovery VM was shut down through libvirt. The host confirmed both `arch-desktop-recovery-test` and the original `arch-desktop-foundation-test` were `shut off`.
- Post-shutdown `qemu-img check` reported no errors for both the standalone recovery backing image and the recovery overlay. The backing image reported `corrupt: false`.
- Post-test `qemu-img compare` confirmed that the original VM disk and standalone recovery backing image remain logically identical. The recovery overlay remains a separate QCOW2 writable layer backed by that image; its reported virtual capacity is 80 GiB and physical allocation was approximately 15.8 MiB after the boot test.
- The recovery boot, graphical login, core desktop launchers, Waybar autostart, clean shutdown, and post-test disk-integrity checks are therefore **passed**.
- Not tested in this recovery session: audio playback/capture, clipboard integration, guest-agent functions, and a post-recovery configuration redeployment. These are not claimed as passed.
- **Credential security hold:** the guest image contains a previously authenticated GitHub CLI credential saved in plain text. The recovery VM remained offline throughout this drill. Do not attach a network interface to the original guest, recovery guest, or any clone until the GitHub CLI OAuth authorization has been revoked in GitHub account settings and stored guest credentials have been removed. Do not publish or share these VM images.
- M1 remains open because a second independent clean Arch installation on a separate disposable virtual disk has not yet been completed.

