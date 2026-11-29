# Application Profiles

## Design

The application installer separates package metadata from orchestration:

- `manifests/base.txt` contains the minimum desktop foundation.
- `manifests/applications.toml` declares optional application profiles and each package source.
- `scripts/install/install_applications.py` resolves profile inheritance, validates references, checks installed state, verifies package availability and resolves the package transaction in print-only mode.
- `install.sh` performs the application preflight before the first system change and invokes the selected profile within the one-command workflow.

## Browser: Firefox Nightly

The default `communication` profile installs `firefox-nightly` from the Arch User Repository (AUR), not the stable `firefox` package from the official repositories. The default `desktop` profile includes `communication`, so it also includes Firefox Nightly.

Because AUR build recipes execute third-party build instructions, this package is deliberately subject to the project's AUR safety policy: `--allow-aur` must be explicitly supplied and `paru` must already be installed. The installer does not bootstrap an AUR helper. Firefox Nightly is an experimental development channel and may be less stable than the regular Firefox release.

## Sources

### Official Arch repositories

Official packages are queried with `pacman -Si` and installed with `sudo pacman -S --needed`. Pacman resolves transitive dependencies during its normal transaction. The installer does not use `--noconfirm`.

### AUR

AUR packages are disabled unless `--allow-aur` is supplied. An existing `paru` installation is required; helper bootstrapping is deliberately out of scope. Availability is checked with `paru -Si`, and installation runs as the normal user with `paru -S --needed`. Never run an AUR helper as root. Review PKGBUILDs before accepting the transaction.

No arbitrary repository URL, shell command, install script, or remote binary can be placed in the manifest. Only the enumerated `official` and `aur` source types are accepted.

## Preflight and dry-run

The dry-run reports selected profile packages and whether each is already installed or planned. It checks package metadata and uses pacman/paru print-only sync operations to test dependency resolution; it fails closed when a package is unavailable, an AUR package lacks explicit opt-in, or `paru` is absent. It does not refresh package databases or modify the host. A stale sync database must be refreshed separately by the administrator.

The unified installer repeats the preflight before showing its apply confirmation, so unavailable applications are detected before base packages, configuration, services or storage settings are changed.

## Commands

```bash
bash install.sh --dry-run --allow-aur
bash install.sh --dry-run --profile gaming
bash install.sh --dry-run --profile external --allow-aur
```

The default profile is `desktop`. Application selection never changes the storage allowlist or accesses `/mnt/storage`.
