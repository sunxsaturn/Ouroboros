# Application Profiles

## Delivery policy

The project uses official Arch repositories first and Flathub second:

1. Use `pacman` for applications, libraries, drivers and system-integrated tools available in the official Arch repositories.
2. Use Flatpak from the official Flathub remote for desktop applications not available through the official Arch repositories.

Flatpak itself is an official Arch package and is included in the base package manifest. The Flathub remote is added only when a selected profile needs Flatpak applications. No other remote is accepted by the application manifest.

## Profiles

| Profile | Includes |
|---|---|
| `desktop` | `communication` + `audio` |
| `communication` | Firefox from the official Arch repositories |
| `audio` | EasyEffects, qpwgraph, Guitarix and Calf from the official Arch repositories |
| `gaming` | Steam, RPCS3 and Prism Launcher from the official Arch repositories |
| `flatpak` | Discord, Spotify, Whatsie, REAPER and Heroic Games Launcher from Flathub |
| `full` | `desktop` + `gaming` + `flatpak` |

## Flathub application IDs

| Application | Application ID | Notes |
|---|---|---|
| Discord | `com.discordapp.Discord` | Sandbox limitations include game-activity process detection |
| Spotify | `com.spotify.Client` | Flathub marks this community package unverified |
| Whatsie | `com.ktechpit.whatsie` | Flathub listing maintained by its publisher |
| REAPER | `fm.reaper.Reaper` | Flathub marks this community package unverified |
| Heroic Games Launcher | `com.heroicgameslauncher.hgl` | Upstream project documents Flathub as a Linux installation route |

Unverified means the Flathub publisher has not completed Flathub's verification process; it is not by itself a security verdict. Application sandbox permissions, device access, audio integration, game-controller access and compatibility with Hyprland must be tested before stable acceptance.

## Manifest and validation

`manifests/applications.toml` stores a fixed source type and, for Flatpak entries, an explicit application ID. The loader accepts only `official` and `flatpak` sources. It validates application IDs and rejects arbitrary remotes, URLs, shell commands or install scripts.

Profile resolution deduplicates applications and detects unknown references and dependency cycles. Official packages are checked with `pacman -Q`, `pacman -Si` and a print-only dependency-resolution call. Flatpak entries are checked against the configured Flathub remote when it exists. On a first-time setup, the dry-run states that the remote will be configured during apply; the installer then adds Flathub and verifies every selected application ID before installing anything from it.

## Installation behavior

- The application helper must run as the normal desktop user, never as root.
- Official Arch packages are installed with `sudo pacman -S --needed`.
- Flatpak applications are installed system-wide from the fixed `flathub` remote.
- The unified installer obtains authorization and confirmation before applying changes.
- Flatpak installation is non-interactive only after the user's explicit approval of the unified installer plan.
- A failed application-ID lookup stops the Flatpak transaction.
- The installer does not modify sandbox overrides or broaden application permissions automatically.

## Commands

```bash
bash install.sh --dry-run
bash install.sh --dry-run --profile gaming
bash install.sh --dry-run --profile flatpak
bash install.sh --dry-run --profile full
```

The default profile is `desktop`. Application selection never changes the storage allowlist or accesses `/mnt/storage`.

## References

- [ArchWiki: Flatpak](https://wiki.archlinux.org/title/Flatpak)
- [Arch Linux package: flatpak](https://archlinux.org/packages/extra/x86_64/flatpak/)
- [Flathub: Discord](https://flathub.org/apps/com.discordapp.Discord)
- [Flathub: Spotify](https://flathub.org/apps/com.spotify.Client)
- [Flathub: Whatsie](https://flathub.org/apps/com.ktechpit.whatsie)
- [Flathub: REAPER](https://flathub.org/apps/fm.reaper.Reaper)
- [Flathub: Heroic Games Launcher](https://flathub.org/apps/com.heroicgameslauncher.hgl)
