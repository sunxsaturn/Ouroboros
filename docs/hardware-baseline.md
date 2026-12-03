# Hardware and Host Baseline

## Owner-reported target (not independently verified by this document)

| Item | Reported target | Verification state |
|---|---|---|
| CPU | AMD Ryzen 5 7600X | Pending read-only inventory |
| GPU | AMD Radeon RX 6750 XT, 12 GB | Pending PCI/device and driver check |
| Memory | 32 GB DDR5 | Pending inventory |
| Motherboard | Gigabyte B650M GAMING WIFI | Pending DMI/PCI inventory |
| Display | DP-2, 2560×1440 at 155 Hz | Reference target; verify current connector and EDID before deploying the fixed Lua mode |
| Current OS | Arch Linux | Reported current project host; confirm via collector |
| Session | Hyprland on Wayland | Desktop boot confirmed; confirm via collector |

This table records the project host target and owner-reported information; it is not a live audit or an acceptance report. CI success does not independently verify every hardware row. The project must not make host changes based on this table.

## Verification

Run `bash scripts/host/collect-baseline.sh` from the repository root. The script is read-only and does not require elevated privileges. Check the output for personally identifying details before posting it.

The read-only baseline collector includes block-device UUIDs, filesystem types and current mountpoints. It does not change disks or mount state.
