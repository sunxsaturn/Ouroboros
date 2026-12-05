# Complete Workstation Applications

## Fixed installation policy

The project has **one application set only**. Every normal installation selects every entry in `manifests/applications.toml`. There is no application subset selection or optional application group.

**Priority 1: native packages from official Arch Linux repositories. Priority 2: Flatpak from Flathub. AUR is permanently forbidden.**

For every application, prefer a suitable package in the official Arch repositories. Use Flathub only when no suitable official native package is available. Never use AUR, an AUR helper, PKGBUILD, source build sourced from AUR, or a third-party native package repository.

The manifest accepts exactly two delivery sources:
- `official`: a package name pinned to one of the stable official repositories (`core`, `extra` or `multilib`) and installed through a repository-qualified `pacman` target.
- `flatpak`: a fixed Flathub app ID used only as a fallback.

Any other source, including `aur`, is rejected. All native package targets are preflighted before system changes. Flatpak fallback references are prepared and verified before the native application transaction begins.

## Complete application set

| Application | Package / app ID | Source |
|---|---|---|
| Hyprshot screenshot utility | `hyprshot` | Official `extra` |
| Firefox stable | `firefox` | Official `extra` |
| EasyEffects | `easyeffects` | Official `extra` |
| qpwgraph | `qpwgraph` | Official `extra` |
| Guitarix | `guitarix` | Official `extra` |
| Calf plugins | `calf` | Official `extra` |
| Steam 32-bit OpenGL | `lib32-mesa` | Official `multilib` |
| Steam 32-bit Vulkan (RADV) | `lib32-vulkan-radeon` | Official `multilib` |
| Steam | `steam` | Official `multilib` |
| Prism Launcher | `prismlauncher` | Official `extra` |
| Heroic Games Launcher | `com.heroicgameslauncher.hgl` | Flathub |
| Discord | `com.discordapp.Discord` | Flathub |
| Spotify launcher | `spotify-launcher` | Official `extra` |
| Whatsie | `com.ktechpit.whatsie` | Flathub |
| REAPER | `reaper` | Official `extra` |

Hyprshot is the required Hyprland screenshot utility. Its official Arch package automatically installs its runtime dependencies, including Grim for pixel capture, Slurp for interactive selection, jq, libnotify and wl-clipboard. These are dependencies, not separate user-facing screenshot applications. **Print Screen** captures the active monitor, **Super + Print Screen** captures the active window, and **Super + Shift + Print Screen** selects a region. Captures are saved under the Pictures location (or `XDG_PICTURES_DIR`) and copied to the clipboard.

Spotify is delivered through the official `extra/spotify-launcher` package, which fetches and launches Spotify's upstream Linux client. The base system includes `pipewire-jack`, the official PipeWire JACK compatibility layer required by native Guitarix and useful for REAPER.

## Bundled Ouroboros utility applications

The GTK4 **Image Viewer** is shipped directly by the repository and installed by the Settings/application deployer. It is intentionally not a sixteenth manifest record: its GTK4/Gdk dependencies are already included in the base workstation. Opening one image automatically discovers the supported image files in its containing folder and enables Previous/Next in natural filename order while keeping that image selected. It skips non-image files and subfolders, accepts folder paths directly and displays original pixel resolution. The current image can be moved to the desktop Trash after a confirmation; Trash failures are reported and never trigger permanent deletion.

## Source and safety validation

`manifests/applications.toml` contains one fixed `workstation` set referencing all 15 application records. The installer rejects missing or unknown application references, invalid package names, invalid app IDs, unsupported sources and unapproved repositories.

Before installation, native packages are checked against their exact enabled official repositories, including when already installed. Installed native targets classified by Pacman as foreign are rejected. The installer rejects any configured Pacman repository outside `core`, `extra` and `multilib`. This checks the active repository configuration and current sync-database classification; it is not cryptographic proof of a package's original installation history.

Flatpak itself is installed from official `extra/flatpak` when needed. The installer rejects a foreign Flatpak package, rejects system remotes other than the canonical Flathub URL, and checks that already-installed fallback apps report `flathub` as their origin. All three declared fallback app references are validated before native applications are installed. No sandbox permission is widened automatically.

## Installation behavior

The apply path is fully unattended after preflight. Pacman uses `--noconfirm`; Flatpak uses `--noninteractive --assumeyes`. The application helper does not ask for interactive approval. The only expected interactive input is sudo authentication when the system requires it.

- Run the installer as the normal desktop user, never as root.
- The one fixed application set is always selected; no application selection flag exists.
- Native applications install first using repository-qualified targets such as `extra/firefox` and `multilib/steam`.
- Flatpak comes from official Arch Extra. Flathub is added only as required and only at its canonical URL.
- All declared fallback references are prepared and verified before the native application transaction.
- Application installation is automatic after the unified installer's complete preflight; it does not display a yes/no confirmation. Sudo may request the account password to authorize privileged operations.
- No AUR, helper, PKGBUILD or third-party native repository is ever used.

## Commands

```bash
bash install.sh --dry-run
bash install.sh --apply
```

The only installer mode choice is whether to preview or apply the complete workstation installation. The full set is always selected. Application installation never changes the storage allowlist or accesses `/mnt/storage`.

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
- [Whatsie on Flathub](https://flathub.org/en/apps/com.ktechpit.whatsie)
