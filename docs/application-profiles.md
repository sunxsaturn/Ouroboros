# Application Profiles

## Non-negotiable delivery policy

**Priority 1: native packages from official Arch Linux repositories. Priority 2: Flatpak from Flathub. AUR is permanently forbidden.**

For every application, prefer a suitable package in the official Arch repositories. Use Flathub only when no suitable official native package is available. Never use AUR, an AUR helper, PKGBUILD, source build sourced from AUR, or a third-party native package repository.

The manifest accepts exactly two sources:
- `official`: a package name pinned to one of the stable official repositories (`core`, `extra` or `multilib`) and installed through a repository-qualified `pacman` target.
- `flatpak`: a fixed Flathub app ID used only as a fallback.

Any other source, including `aur`, is rejected. Native packages are installed before Flatpak fallbacks. The installer preflights every selected native package against its exact official repository. On apply, it prepares Flathub and verifies every fallback reference before starting the native application transaction.

## Profiles

| Profile | Applications | Preferred delivery |
|---|---|---|
| `desktop` | Firefox stable; EasyEffects, qpwgraph, Guitarix, Calf | Official Arch |
| `communication` | Firefox stable | Official Arch |
| `audio` | EasyEffects, qpwgraph, Guitarix, Calf | Official Arch |
| `gaming` | Steam with native AMD 32-bit Mesa/RADV support, Prism Launcher; RPCS3 and Heroic | Official Arch for first two; Flathub fallback for RPCS3 and Heroic |
| `communication-extras` | REAPER and Spotify launcher; Discord and Whatsie | Official Arch for REAPER and Spotify launcher; Flathub fallback for Discord and Whatsie |
| `all-applications` / `full` | All applications | Native-first mixed profile |

## Native official Arch packages

| Application | Official package | Repository | Notes |
|---|---|---|
| Firefox stable | `firefox` | `extra` | Nightly is not used |
| EasyEffects | `easyeffects` | `extra` | Native PipeWire integration |
| qpwgraph | `qpwgraph` | `extra` | Native PipeWire graph manager |
| Guitarix | `guitarix` | `extra` | Uses the `pipewire-jack` host compatibility package |
| Calf plugins | `calf` | `extra` | Native LV2 plugin suite |
| Steam 32-bit OpenGL | `lib32-mesa` | `multilib` | AMD 32-bit OpenGL driver |
| Steam 32-bit Vulkan | `lib32-vulkan-radeon` | `multilib` | Explicit RADV provider; avoids an incorrect vendor-default choice |
| Steam | `steam` | `multilib` | Official repository must be enabled |
| RPCS3 | `net.rpcs3.RPCS3` | Flathub fallback; official Arch package is not available |
| Prism Launcher | `prismlauncher` | `extra` | Official repository package |
| REAPER | `reaper` | `extra` | Official repository package |

## Flathub fallback applications

| Application | Fixed Flathub ID | Notes |
|---|---|---|
| RPCS3 | `net.rpcs3.RPCS3` | Flathub fallback; no suitable official Arch package is currently listed |
| Heroic Games Launcher | `com.heroicgameslauncher.hgl` | Wine/Proton runtime and library access require physical acceptance |
| Discord | `com.discordapp.Discord` | Game Activity process detection is restricted in the sandbox |
| Whatsie | `com.ktechpit.whatsie` | Flathub fallback |

Spotify is delivered natively through the official `extra/spotify-launcher` package, which fetches and launches Spotify's upstream Linux client. The base system includes `pipewire-jack`, the official PipeWire JACK compatibility layer required by native Guitarix and useful for REAPER.

Flathub is the only permitted Flatpak remote. Flatpak itself is installed from the official Arch Extra repository and only when a selected profile requires a fallback. The installer does not silently broaden sandbox permissions.

## Manifest and validation

`manifests/applications.toml` records each application source explicitly. Native records must contain a validated package name and an explicit official repository (`core`, `extra` or `multilib`), with no Flatpak fields. Every pacman install target is repository-qualified (for example, `extra/firefox`), so a similarly named package in a third-party repository cannot be selected. Flatpak records must contain a validated app ID and optional safe branch, and no native package field. Arbitrary remotes, URLs, shell commands, install scripts, unknown sources and AUR declarations are rejected.

Profile resolution deduplicates applications and detects unknown references and dependency cycles. Before accepting a native target, preflight confirms its declared official repository is enabled and the package exists there, including when the package is already installed. It also checks that an installed declared native target is not listed by Pacman as foreign. The installer rejects any configured Pacman repository outside `core`, `extra` and `multilib`. This checks the active repository configuration and current sync-database classification; it is not cryptographic proof of the package's original installation history.

For Flatpak fallbacks, preflight requires the Flatpak client to be available or explicitly planned from official `extra/flatpak`, verifies the installed Flatpak package is not foreign, rejects system-wide remotes other than the canonical Flathub URL, and checks that an already-installed fallback reports `flathub` as its origin. If an official package or approved remote cannot be verified, the installer blocks rather than silently searching AUR or another source; a Flatpak fallback must be explicitly declared in the manifest.

## Installation behavior

- The application helper runs as the normal desktop user, never as root.
- Native packages are installed first using repository-qualified targets such as `sudo pacman -S --needed extra/firefox`; only `core`, `extra` and `multilib` are accepted. No helper is invoked.
- Flatpak fallback packages are installed after native package installation succeeds; their availability is verified first.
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
bash install.sh --dry-run --profile all-applications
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
