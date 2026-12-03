# System Architecture

## Design

The project is a single Git monorepository. GitHub stores source code, manifests, configuration, tests, documentation and release records. The owner's physical Arch workstation is the primary hardware target and the restricted self-hosted integration runner.

```text
GitHub repository
  ├── trusted pushes to main and the M4 integration branch
  ├── allowlisted same-repository owner-authored pull requests
  │       │
  │       ▼
  │   Physical self-hosted runner
  │       ├── manifest and safety validation
  │       ├── standard-library automated tests
  │       ├── shell syntax checks
  │       ├── application-source preflight
  │       └── non-privileged installer dry-runs
  │
  └── versioned manifests and configuration
                  │
                  ▼
       Explicit Arch post-install setup
                  │
      ┌───────────┼────────────┐
      ▼           ▼            ▼
   Hyprland    AMD stack    PipeWire
   SDDM        Mesa/Vulkan  WirePlumber
   Kitty       Network      Waybar
   Fuzzel      Manager      Zsh
```

The Physical CI workflow checks both the event type and, for pull requests, that the head repository is this repository and the author is the project owner. Forks, untrusted branches, issue-comment commands and privileged installer execution are not accepted by this runner.

## Physical installation boundary

The project targets the owner's physical Arch workstation. The base OS is installed with the official Arch ISO and the supported guided `archinstall` workflow. Physical storage selection remains a deliberate human decision. Project scripts operate only after Arch is installed.

The installer does not partition, format, repair or repartition disks. It discovers all eligible attached data filesystems and configures UUID-based persistent mounts below `/mnt`; `/mnt/storage` is an ordinary allowed mountpoint. Root, boot, EFI, swap, unformatted, locked-encrypted and unsupported volumes are skipped. The unified installer is a convenience orchestrator, not a substitute for reviewing the plan before applying it.

## Desktop session

- Display manager: SDDM.
- Session: Hyprland on Wayland, using the deployed Lua configuration.
- User interface: Kitty, Fuzzel, Waybar and Zsh.
- Authentication agent: polkit + polkit-gnome agent.
- Portals: xdg-desktop-portal with Hyprland and GTK backends.
- Networking: NetworkManager.
- Audio: PipeWire + WirePlumber.
- Graphics: in-kernel `amdgpu` plus Mesa and RADV Vulkan; no proprietary AMDGPU-PRO stack.

## Configuration strategy

The deployed Hyprland configuration is the single Lua source at `config/hyprland/hyprland.lua`. Monitor connector names and available modes are hardware-specific and must be discovered on the actual display. The reference workstation uses DP-2 at 2560×1440 and 155 Hz; this machine-specific setting must not be generalized to other displays without discovery.

## Update and recovery strategy

The unified installer deploys the allowlisted Hyprland Lua configuration through a transaction wrapper: it snapshots the prior file, records transaction state, and restores the prior file if deployment fails. This transaction does not cover package or Flatpak operations, services, boot entries, mounts or system upgrades. System package upgrades remain a separate operation. Kernel, bootloader, graphics stack and critical service changes require explicit approval and a recovery path. CI must never run the installer or privileged host modifications.
