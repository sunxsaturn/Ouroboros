# Quality Assurance Strategy

## M0 automated checks

- Parse the TOML desktop defaults with Python's standard library.
- Validate package-name syntax and duplicate-free package manifests.
- Verify the protected storage path is present in the policy.
- Run standard-library unit tests.
- Run bash -n over every project shell script, including the unified installer.
- Exercise the unified installer and configuration deployer's dry-run behavior without applying changes.
- Run on the restricted self-hosted runner for trusted pushes to main only. The runner security boundary and remaining limitations are documented in runner-security.md.

## M1 bare-metal foundation

- Confirm the base package manifest is installed on the physical Arch system.
- Confirm SDDM login and the Hyprland session.
- Confirm Waybar, Kitty, Fuzzel and Thunar launch.
- Keep the installer dry-run and repeatability checks separate from claims about a clean-system end-to-end install.
- Do not partition, format, mount disks, edit fstab, or modify protected storage as part of validation.

## M2 nested compositor and physical hardware

- Launch a second Hyprland instance as a window inside the active parent Wayland session using the nested test procedure in qa/nested-hyprland-test.md.
- Verify the nested compositor starts and exits, then confirm the parent compositor remains responsive.
- Manually confirm nested rendering, keyboard input, pointer input and window management.
- Verify lspci -nnk, glxinfo -B, vulkaninfo --summary and vainfo on the physical workstation as available.
- Confirm the RX 6750 XT uses amdgpu and RADV Vulkan initializes.
- Confirm the monitor's actual EDID modes before selecting a fixed resolution/refresh rate.
- Verify PipeWire/WirePlumber default sink/source, qpwgraph routing, microphone capture and playback.
- Verify us(intl) dead keys, NetworkManager, Bluetooth and intended disk mounts using stable UUIDs.
- Keep storage inspection read-only. Never modify /mnt/storage.

## Release gate

A green static CI is not evidence that the installer completed a clean install, that nested input/rendering works, or that physical AMD graphics, the target refresh rate, audio, networking, or recovery is working. Those claims require recorded output from the relevant target environment. Any critical failure blocks a stable release.
