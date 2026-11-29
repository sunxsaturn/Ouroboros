# Application Profiles

## Non-negotiable delivery policy

**Priority 1: native packages from official Arch Linux repositories. Priority 2: Flatpak from Flathub. AUR is permanently forbidden.**

For every application, prefer a suitable package in the official Arch repositories. Use Flathub only when no suitable official native package is available. Never use AUR, an AUR helper, PKGBUILD, source build sourced from AUR, or a third-party native package repository.

The manifest accepts exactly two sources:
- `official`: a package name installed directly with `pacman` from configured official Arch repositories.
- `flatpak`: a fixed Flathub app ID used only as a fallback.

Any other source, including `aur`, is rejected. Native packages are installed before Flatpak fallbacks. The installer preflights every selected native package against the official pacman database and every configured Flatpak app/branch against Flathub before applying changes.

## Profiles

| Profile | Applications | Preferred delivery |
|---|---|---|
| `desktop` | Firefox stable; EasyEffects, qpwgraph, Guitarix, Calf | Official Arch |
| `communication` | Firefox stable | Official Arch |
| `audio` | EasyEffects, qpwgraph, Guitarix, Calf | Official Arch |
| `gaming` | Steam, Prism Launcher; RPCS3 and Heroic | Official Arch for first two; Flathub fallback for RPCS3 and Heroic |
| `communication-extras` | REAPER and Spotify launcher; Discord and Whatsie | Official Arch for REAPER and Spotify launcher; Flathub fallback for Discord and Whatsie |
| `flatpak` / `full` | All applications | Native-first mixed profile |

## Native official Arch packages

| Application | Package | Notes |
|---|---|---|
| Firefox stable | `firefox` | Nightly is not used |
| EasyEffects | `easyeffects` | Native PipeWire integration |
| qpwgraph | `qpwgraph` | Native PipeWire graph manager |
| Guitarix | `guitarix` | Use PipeWire JACK compatibility |
| Calf plugins | `calf` | Native plugin bundle |
| Steam | `steam` | Official `multilib` repository must be enabled; AMD systems need the matching 32-bit Mesa/Vulkan driver, including `lib32-vulkan-radeon` |
| RPCS3 | `net.rpcs3.RPCS3` | Flathub fallback; official Arch package is not available |
| Prism Launcher | `prismlauncher` | Official repository package |
| REAPER | `reaper` | Official repository package |

## Flathub fallback applications

| Application | Fixed Flathub ID | Notes |
|---|---|---|
| Heroic Games Launcher | `com.heroicgameslauncher.hgl` | Wine/Proton runtime and library access require physical acceptance |
| Discord | `com.discordapp.Discord` | Game Activity process detection is restricted in the sandbox |
| Spotify | `spotify-launcher` | Official Arch package; launches the upstream Spotify client |
| Whatsie | `com.ktechpit.whatsie` | Flathub fallback |

Flathub is the only permitted Flatpak remote. Flatpak itself is installed from the official Arch Extra repository and only when a selected profile requires a fallback. The installer does not silently broaden sandbox permissions.

## Manifest and validation

`manifests/applications.toml` records each application source explicitly. Native records must contain a validated package name and an explicit official repository (`core`, `extra` or `multilib`), with no Flatpak fields. Every pacman install target is repository-qualified (for example, `extra/firefox`), so a similarly named package in a third-party repository cannot be selected. Flatpak records must contain a validated app ID and optional safe branch, and no native package field. Arbitrary remotes, URLs, shell commands, install scripts, unknown sources and AUR declarations are rejected.

Profile resolution deduplicates applications and detects unknown references and dependency cycles. Preflight checks whether native packages are already installed, then confirms missing packages exist in the configured official Arch repositories. Flatpak fallback references are checked against Flathub before installation. If an official package is unavailable, the installer blocks rather than silently searching AUR; a Flatpak fallback must be explicitly declared in the manifest.

## Installation behavior

- The application helper runs as the normal desktop user, never as root.
- Native packages are installed first using repository-qualified targets such as `sudo pacman -S --needed extra/firefox`; only `core`, `extra` and `multilib` are accepted. No helper is invoked.
- Flatpak fallback packages are installed only after native package installation succeeds.
- Flatpak itself comes from official Arch repositories.
- Flathub is added only when a selected fallback needs it.
- Flatpak installs are system-wide and non-interactive only after explicit approval.
- All declared Flatpak fallbacks are prepared and verified before any native application transaction begins. A failed native package or Flathub lookup blocks the application transaction.
- No sandbox override is added automatically.
- No AUR, helper, PKGBUILD or third-party native repository is ever used.

## Commands

```bash
bash install.sh --dry-run
bash install.sh --dry-run --profile gaming
bash install.sh --dry-run --profile flatpak
bash install.sh --dry-run --profile full
```

Application selection never changes the storage allowlist or accesses `/mnt/storage`.

## References

- [Arch Linux package database](https://archlinux.org/packages/)
- [Arch Linux Steam guidance](https://wiki.archlinux.org/title/Steam)
- [Arch Linux EasyEffects package](https://archlinux.org/packages/extra/x86_64/easyeffects/)
- [Arch Linux qpwgraph package](https://archlinux.org/packages/extra/x86_64/qpwgraph/)
- [Arch Linux Guitarix package](https://archlinux.org/packages/extra/x86_64/guitarix/)
- [Arch Linux REAPER package](https://archlinux.org/packages/extra/x86_64/reaper/)
- [Arch Linux Prism Launcher package](https://archlinux.org/packages/extra/x86_64/prismlauncher/)
- [Flathub setup](https://flathub.org/en/setup)
- [Heroic on Flathub](https://flathub.org/en/apps/com.heroicgameslauncher.hgl)
- [Discord on Flathub](https://flathub.org/en/apps/com.discordapp.Discord)
- [Spotify on Flathub](https://flathub.org/en/apps/com.spotify.Client)
- [Whatsie on Flathub](https://flathub.org/en/apps/com.ktechpit.whatsie)
