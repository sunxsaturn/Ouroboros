# System Architecture

## Design

The project is a single Git monorepository. GitHub stores source code, manifests, configuration, tests, documentation and release records. The workstation is the primary hardware target and, once secured, the primary self-hosted integration runner.

```text
GitHub repository
  ├── pull requests / pushes ──> GitHub-hosted static CI
  ├── trusted release branch ──> (future) gated workstation runner
  └── versioned manifests and configuration
                                  │
                                  ▼
                    Explicit Arch post-install setup
                                  │
                ┌─────────────────┼─────────────────┐
                ▼                 ▼                 ▼
             Hyprland          AMD stack        PipeWire
             SDDM              Mesa/Vulkan      WirePlumber
             Kitty             NetworkManager   qpwgraph later
             Fuzzel            Waybar           EasyEffects later
             Zsh
```

## Installation boundary

The project does not own partitioning or filesystem creation. The base OS is installed with the official Arch ISO and the supported guided `archinstall` workflow. Physical storage selection remains a deliberate human decision. Project scripts operate only after Arch is installed, and the initial package script changes packages only.

For repeatability, the initial installation acceptance path uses a disposable QEMU/KVM virtual disk. A clean Arch VM is installed, configured, rebooted, logged into, and restored from a known snapshot before destructive-operation tests. No physical host block device is passed through.

## Desktop session

- Display manager: SDDM.
- Session: Hyprland on Wayland.
- User interface: Kitty, Fuzzel, Waybar and Zsh.
- Authentication agent: polkit + polkit-gnome agent.
- Portals: xdg-desktop-portal with Hyprland and GTK backends.
- Networking: NetworkManager.
- Audio: PipeWire + WirePlumber.
- Graphics: in-kernel `amdgpu` plus Mesa and RADV Vulkan; no proprietary AMDGPU-PRO stack.

Hyprland is not launched through UWSM in the initial baseline. Upstream documentation describes UWSM integration as experimental for users who understand its behavior; it can be evaluated later as a separate change.

## Configuration strategy

Configuration is modular and deployed only after tests: compositor core, input, monitors, services and application autostart are separate. Monitor connector names and available modes must be discovered on the actual display. The requested 2560×1440 at 155 Hz is a target, not an assumption about EDID or cable capability.

## Update strategy

Project configuration updates are staged, backed up, validated, and rolled back on failure. System package upgrades remain a separate operation. Kernel, bootloader, graphics stack and critical service changes require explicit approval and a recovery path.
