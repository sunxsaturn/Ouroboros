# Quality Assurance Strategy

## M0 automated checks

- Parse the TOML desktop defaults with Python's standard library.
- Validate package-name syntax and duplicate-free package manifests.
- Verify the protected storage path is present in the policy.
- Run standard-library unit tests.
- Run `bash -n` over every project shell script.
- Run all checks on GitHub-hosted infrastructure only.

## M1 disposable Arch tests

- Install Arch twice from a clean VM disk using the documented procedure.
- Apply the package baseline and confirm all packages resolve from official repositories.
- Reboot twice and verify SDDM login to Hyprland.
- Validate NetworkManager, PipeWire/WirePlumber and portal services.
- Test recovery from an intentionally broken user configuration by restoring a snapshot.
- Keep VM logs, package inventory and test results as artifacts.

## M2 physical integration

- Verify `lspci -nnk`, `glxinfo -B`, `vulkaninfo --summary` and `vainfo` as available.
- Confirm the RX 6750 XT uses `amdgpu`, RADV Vulkan initializes, and both 64-bit and 32-bit Vulkan work after multilib is introduced.
- Confirm the monitor's actual EDID modes before selecting 2560×1440 at 155 Hz.
- Verify PipeWire default sink/source, qpwgraph routing, microphone capture and playback.
- Verify `us(intl)` dead keys and all intended disk mounts using stable UUIDs.
- Reboot/login tests and collect journal logs after a clean boot.

## Release gate

A green static CI is not evidence of a working desktop. Hardware and end-to-end claims require recorded test output on the target environment. Any critical failure blocks a stable release.
