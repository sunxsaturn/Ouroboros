# Hardware and Host Baseline

## Owner-reported target (not independently verified in this session)

| Item | Reported target | Verification state |
|---|---|---|
| CPU | AMD Ryzen 5 7600X | Pending read-only inventory |
| GPU | AMD Radeon RX 6750 XT, 12 GB | Pending PCI/device and driver check |
| Memory | 32 GB DDR5 | Pending inventory |
| Motherboard | Gigabyte B650M GAMING WIFI | Pending DMI/PCI inventory |
| Display | 2560×1440 at 155 Hz | Pending connector/EDID/mode check |
| Current OS | Debian 13 was previously reported | Must revalidate before runner setup |
| Session | Wayland was previously reported | Must revalidate |

The table records requirements and previously supplied information; it is not a live audit. The project must not make host changes based on this table.

## Verification

Run `bash scripts/host/collect-baseline.sh` from the repository root. The script is read-only and does not require elevated privileges. Check the output for personally identifying details before posting it.
