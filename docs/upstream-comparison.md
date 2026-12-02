# Ouroboros — upstream comparison and design decisions

**Research date:** 2026-12-01

This comparison examined public source files from [HyDE](https://github.com/HyDE-Project/HyDE) and the [LinuxBeginnings continuation of JaKooLit's Arch-Hyprland installer](https://github.com/LinuxBeginnings/Arch-Hyprland). The goal is to learn from their implementation patterns, not to import their entire configuration or weaken Ouroboros' safety boundaries.

## What the upstream projects do well

| Area | HyDE | JaKooLit / LinuxBeginnings | Ouroboros position |
|---|---|---|---|
| Installation planning | The installer supports separate install, restore and service operations, plus a test-run mode. | The installer supports `--dry-run` and file-based `--preset` selection. | Ouroboros already has a plan-only install path, explicit apply confirmation, manifest validation and a restricted physical CI runner. |
| Configuration delivery | A restore map declares preserve, sync, overwrite and backup behavior for user configuration paths. | Small installation helpers can be run independently. | Ouroboros uses versioned user-local bundles, atomic replacement, dated backups and rollback; Settings-only deployment deliberately preserves Waybar and Wallpaper runtime files. |
| Package customization | Extra package lists include optional/commented packages and separate theme or application choices. | A preset can preselect installer checklist options. | Ouroboros intentionally keeps one complete 16-application workstation set, official Arch packages first, fixed Flathub fallbacks and no AUR. Alternate package sets would weaken the tested baseline. |
| Desktop personalization | Wallbash and theme-patching tools support broad theme changes. | The related dots repository and searchable keybinding hints help users discover the desktop. | Ouroboros derives chromatic accents only from the current wallpaper and keeps its neutral surfaces separate. Settings already has a searchable reference for all 32 shipped shortcuts. |
| Hardware/status helpers | HyDE includes integrations and optional package lists for additional desktop tools. | Optional battery, disk and temperature monitor scripts create user services and periodic notifications. | Ouroboros already has CPU, memory, temperature, root-disk and network Waybar modules, plus a read-only Control Center. Separate loops would duplicate existing monitoring. |

## Source files examined

- [JaKooLit continuation installer](https://github.com/LinuxBeginnings/Arch-Hyprland/blob/main/install.sh): supports `--preset` and `--dry-run`, creates an installation log for apply runs, and rejects running as root.
- [Battery monitor](https://github.com/LinuxBeginnings/Arch-Hyprland/blob/main/install-scripts/battery-monitor.sh), [disk monitor](https://github.com/LinuxBeginnings/Arch-Hyprland/blob/main/install-scripts/disk-monitor.sh), and [temperature monitor](https://github.com/LinuxBeginnings/Arch-Hyprland/blob/main/install-scripts/temp-monitor.sh): optional user-level monitor services. The temperature helper calls `sudo sensors-detect --auto`; Ouroboros will not copy that privileged hardware-detection step into an unattended install.
- [HyDE installer](https://github.com/HyDE-Project/HyDE/blob/master/Scripts/install.sh): supports separate install, restore, service and pre-install operations, as well as a test-run flag. Its install documentation warns about conflicts with existing desktop configuration and changes involving the bootloader, display manager and package-manager configuration.
- [HyDE optional package list](https://github.com/HyDE-Project/HyDE/blob/master/Scripts/pkg_extra.lst) and [configuration restore map](https://github.com/HyDE-Project/HyDE/blob/master/Scripts/restore_cfg.psv): separate optional packages from dotfile-copy policy and explicitly distinguish preserve, sync, overwrite and backup behavior.

## Improvement adopted: offline Quick Start

The Control Center now includes a **Quick Start** page with six static cards for Settings, Wallpapers, keyboard shortcuts, Hyprshot, read-only system checks and verified configuration snapshots. It is available without an Internet connection, does not run system probes or change state, and is reachable using **Ctrl + 2**.

## Decisions retained

- Keep the complete workstation application manifest fixed and auditable.
- Keep package installation restricted to official Arch repositories and declared Flathub fallbacks.
- Keep AUR disabled.
- Keep GTK, Qt, Waybar and other chromatic highlights tied to the active wallpaper; do not import Wallbash presets or external theme palettes.
- Keep hardware discovery, package transactions, boot changes and service enablement explicit and separately validated.
- Keep system monitoring integrated with bounded native Waybar/Control Center checks instead of adding unbounded background shell loops.

## Deliberately not copied

Ouroboros will not adopt privileged automatic sensor detection, installer-driven bootloader/display-manager rewrites, destructive directory replacement as a refresh strategy, unreviewed theme packs, or independent background monitor loops that duplicate existing status modules.

Upstream source is useful inspiration, not a substitute for Ouroboros' own reproducible tests and physical-workstation acceptance.
