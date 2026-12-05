# Quality Assurance Strategy

## M0 — automated validation

- Parse TOML defaults and manifests with Python's standard library.
- Validate package syntax, uniqueness, fixed application-set membership and official source policy.
- Verify automatic discovery and persistent mounting of eligible data filesystems, while confirming that no partitioning, formatting or repair is attempted.
- Compile every tracked Python source file without writing bytecode, then run the complete standard-library unit-test suite.
- Run `bash -n` over every tracked project shell script, including host and runner-management utilities.
- Run Physical CI on trusted pushes and allowlisted same-repository owner-authored pull requests only.
- Preflight the complete application set and execute the top-level `install.sh --dry-run` plus component deployment/install dry-runs without privileges or writes.
- Keep the physical-host package/source check read-only and separate from interactive Wayland-session acceptance.

The self-hosted runner's restrictions and limitations are documented in [runner security](runner-security.md).

## M1 / M1.1 — physical installation and applications

Acceptance is performed on the intended physical Arch workstation. Required evidence includes:

- A clean-install rehearsal on an explicitly selected, dedicated target machine.
- The exact fixed base manifest and all 16 application records (12 native applications plus 4 Flathub fallbacks) resolve from their approved sources.
- Official native packages are not foreign; Flathub fallbacks use the canonical Flathub remote and origin.
- The installer dry-run is plan-only and the apply workflow is explicitly approved.
- The desktop boots into Hyprland and the complete application set runs as expected.
- Audio routing, microphone capture/playback, GPU acceleration, gamepad, external libraries and desktop integration are exercised on real hardware.

A successful prior install or a green preflight does not prove clean-install repeatability or runtime compatibility. VM smoke-test records are historical context only; virtual machines and nested compositors are outside the project's acceptance scope.

## M2 — physical hardware integration

- Verify `lspci -nnk`, `glxinfo -B`, `vulkaninfo --summary` and `vainfo` on the physical workstation as available.
- Confirm the RX 6750 XT uses `amdgpu`, RADV Vulkan initializes, and both 64-bit and 32-bit Vulkan work after multilib is introduced.
- Confirm Hyprland enumerates each connected monitor's actual supported modes. Ouroboros selects the highest resolution and then the highest refresh at that resolution after Hyprland starts; saved Studio profiles override automatic selection, and failed switches restore the previous mode.
- Verify GTK prefers Wayland with X11 fallback, the session initializer propagates toolkit variables into systemd and D-Bus activation, Qt retains automatic Wayland-aware scaling, and no forced GDK/Qt global scale factor is set. Verify SDL3 mode exposure and preserve Wine/Proton's default XWayland-compatible behavior.
- Verify the managed Hyprland session exports the SDL Wayland compatibility hints and that a supported native SDL3 game can expose the physical display mode without changing the compositor mode or scale. SDL2 recognizes the mode-emulation hint and legacy `SDL_VIDEODRIVER` backend variable, but does not provide SDL3's scale-to-display hint. Do not infer compatibility for Proton/Windows builds or non-SDL engines. On the owner workstation, Counter-Strike 2 was confirmed to offer 2560×1440 while the monitor remained at 2560×1440 / 155 Hz and scale 1.25.
- Verify PipeWire default sink/source, qpwgraph routing, microphone capture and playback.
- Verify `us(intl)` dead keys and intended disk mounts using stable UUIDs; preserve protected paths.
- Verify persistent Wake-on-LAN configuration and perform a magic-packet test from a second device.

## M3 — backup and recovery

Acceptance exercises the exact allowlisted Hyprland Lua configuration, private snapshots, checksum verification, interrupted restore journals, rollback after a failed configuration deployment and read-only diagnostics. It does not imply whole-system, package, service, mount or power-loss rollback.

## M4 — Control Center

Acceptance covers six-page rendering, read-only probe boundaries, responsive layout, keyboard shortcuts, visible focus, user-local application-menu deployment and system-adaptive light/dark appearance. The live workstation has accepted both high-contrast preview combinations. The Control Center remains unprivileged and read-only.

## Release gate

A green CI or preflight result is not evidence that the physical AMD graphics stack, target refresh rate, every application or recovery workflow is working. Hardware and end-to-end claims require recorded evidence on the target environment. Any critical failure blocks a stable release.
