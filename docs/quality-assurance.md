# Quality Assurance Strategy

## M0 automated checks

- Parse the TOML desktop defaults with Python's standard library.
- Validate package-name syntax and duplicate-free package manifests.
- Verify the protected storage path is present in the policy.
- Run standard-library unit tests.
- Run `bash -n` over every project shell script.
- Run on the restricted self-hosted runner for trusted pushes to `main` only. The runner security boundary and remaining limitations are documented in [runner-security.md](runner-security.md).

## M1 disposable Arch tests

- Install Arch from the official ISO on a disposable VM disk; repeat from a clean disk.
- Apply the package baseline and confirm all packages resolve from official repositories.
- Reboot and verify systemd-boot, SDDM login and Hyprland.
- Validate NetworkManager, PipeWire/WirePlumber, PulseAudio compatibility and portal services.
- Test keyboard layout, terminal, launcher, file manager, panel and automatic startup.
- Validate recovery from a deliberately broken user configuration by restoring a VM snapshot.
- Keep VM logs, package inventory and test results under `docs/qa/`.

The first VM smoke test is recorded in [2026-11-28-vm-smoke-test.md](qa/2026-11-28-vm-smoke-test.md). It is one successful installation run, not a repeatability or recovery pass.

## M2 physical integration

- Verify `lspci -nnk`, `glxinfo -B`, `vulkaninfo --summary` and `vainfo` on the physical workstation as available.
- Confirm the RX 6750 XT uses `amdgpu`, RADV Vulkan initializes, and both 64-bit and 32-bit Vulkan work after multilib is introduced.
- Confirm the monitor's actual EDID modes before selecting 2560×1440 at 155 Hz.
- Verify PipeWire default sink/source, qpwgraph routing, microphone capture and playback.
- Verify `us(intl)` dead keys and intended disk mounts using stable UUIDs; preserve protected paths.
- Reboot/login tests and collect journal logs after a clean boot.

## Release gate

A green static CI or a successful VM smoke test is not evidence that physical AMD graphics, the target refresh rate, every application, or recovery is working. Hardware and end-to-end claims require recorded test output on the target environment. Any critical failure blocks a stable release.
