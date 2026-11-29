# Application Profiles

## Non-negotiable delivery policy

Every user-facing application must be delivered as a Flatpak from the single approved remote, Flathub. This includes stable Firefox, communication, audio, plugin, gaming and emulator applications. Firefox Nightly is excluded.

Native Arch packages are limited to host components that cannot sensibly be sandboxed: kernel, firmware, GPU/Vulkan drivers, Hyprland, PipeWire/WirePlumber, portals, network/system services and Flatpak itself. They come exclusively from official Arch repositories. The application manifest cannot contain native package entries. No AUR, helper, PKGBUILD or third-party native application repository is permitted.

## Profiles

| Profile | Includes |
|---|---|
| `desktop` | `communication` + `audio` |
| `communication` | Stable Firefox |
| `audio` | EasyEffects, qpwgraph, Guitarix and Calf plugins |
| `gaming` | Steam, RPCS3, Prism Launcher and Heroic Games Launcher |
| `communication-extras` | Discord, Spotify, Whatsie and REAPER |
| `flatpak` / `full` | All application profiles |

## Fixed Flathub application IDs

| Application | ID | Notes |
|---|---|---|
| Firefox stable | `org.mozilla.firefox` | Mozilla-verified Flathub listing |
| EasyEffects | `com.github.wwmm.easyeffects` | PipeWire audio effects; Flatpak includes plugin support |
| qpwgraph | `org.rncbc.qpwgraph` | PipeWire graph manager |
| Guitarix | `org.guitarix.Guitarix` | Community Flatpak; verify JACK/PipeWire routing |
| Calf plugins | `org.freedesktop.LinuxAudio.Plugins.Calf//25.08` | Flatpak audio plugin extension |
| Steam | `com.valvesoftware.Steam` | Community package; not Valve-supported |
| RPCS3 | `net.rpcs3.RPCS3` | Community package; not upstream-supported |
| Prism Launcher | `org.prismlauncher.PrismLauncher` | Flathub build |
| Discord | `com.discordapp.Discord` | Game Activity process detection unavailable in sandbox |
| Spotify | `com.spotify.Client` | Community Flatpak package |
| Whatsie | `com.ktechpit.whatsie` | Flathub package |
| REAPER | `fm.reaper.Reaper` | Community Flatpak package |
| Heroic | `com.heroicgameslauncher.hgl` | Flatpak is an upstream-documented installation route; Wine/Proton constraints apply |

Unverified means Flathub has not completed publisher verification; it is not, by itself, a security verdict. Physical acceptance must test the actual workflows: PipeWire graph visibility, Guitarix audio routing and latency, EasyEffects input/output processing, plugin discovery, MIDI/audio devices, game controllers, Vulkan, external game libraries and Wayland behavior.

## Manifest and validation

`manifests/applications.toml` stores only fixed Flathub application IDs and optional fixed branches. The loader rejects any source other than `flatpak`, malformed IDs, unsafe branch strings, arbitrary remotes, URLs, shell commands and install scripts.

Profile resolution deduplicates applications and detects unknown references and dependency cycles. The preflight checks installed IDs and, when Flathub is configured, verifies each app/branch against the remote. During first-time setup the approved apply transaction adds only the official Flathub remote and verifies every selected reference before installation.

## Installation behavior

- The application helper runs as the normal desktop user, never as root.
- Flatpak itself is installed from the official Arch repositories as a host prerequisite.
- Applications are installed system-wide from the fixed `flathub` remote.
- The unified installer obtains authorization and confirmation before applying changes.
- Flatpak installation is non-interactive only after explicit approval of the unified installer plan.
- A failed app/branch lookup stops the Flatpak transaction.
- The installer does not modify sandbox overrides or broaden application permissions automatically.

## Commands

```bash
bash install.sh --dry-run
bash install.sh --dry-run --profile gaming
bash install.sh --dry-run --profile flatpak
bash install.sh --dry-run --profile full
```

Application selection never changes the storage allowlist or accesses `/mnt/storage`.

## References

- [Flathub setup](https://flathub.org/en/setup)
- [Flatpak user vs system installation](https://docs.flathub.org/docs/for-users/user-vs-system-install)
- [Firefox on Flathub](https://flathub.org/en/apps/org.mozilla.firefox)
- [EasyEffects on Flathub](https://flathub.org/en/apps/com.github.wwmm.easyeffects)
- [qpwgraph on Flathub](https://flathub.org/en/apps/org.rncbc.qpwgraph)
- [Guitarix on Flathub](https://flathub.org/en/apps/org.guitarix.Guitarix)
- [Steam on Flathub](https://flathub.org/en/apps/com.valvesoftware.Steam)
- [RPCS3 on Flathub](https://flathub.org/en/apps/net.rpcs3.RPCS3)
- [Prism Launcher on Flathub](https://flathub.org/en/apps/org.prismlauncher.PrismLauncher)
- [Heroic on Flathub](https://flathub.org/en/apps/com.heroicgameslauncher.hgl)
