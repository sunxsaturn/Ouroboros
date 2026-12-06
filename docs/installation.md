# Supported Installation — Ouroboros 1.4.1

## The complete clean-install command

On a clean Arch Linux installation, run the following from an interactive terminal as your normal desktop user:

```bash
curl -fsSL https://raw.githubusercontent.com/sunxsaturn/ouroboros/main/install.sh | bash
```

Run this as your normal desktop user, never as root. The streamed entry point downloads the full repository into a temporary directory, ensures Git/Python are installed if needed, runs the complete preflight, then automatically applies the installation without a confirmation prompt. Pacman and Flatpak routine prompts are non-interactive. The temporary checkout is removed when the installer exits. To preview only, use `curl -fsSL https://raw.githubusercontent.com/sunxsaturn/ouroboros/main/install.sh | bash -s -- --dry-run`.

## Required starting state

- Arch Linux is installed, network access works, and the user has a writable home directory.
- The user has working `sudo` access.
- Git and Python are installed by the bootstrap command above.
- The command runs from a real interactive terminal so sudo can request the user's password when needed. There are no yes/no installation confirmations; Pacman and Flatpak package-manager prompts are automatically approved.

The project does not install Arch from an ISO or choose partitions. The Arch operating system must already be installed.

## What install.sh delivers

The root `install.sh` is the single complete-workstation entry point. Running it without arguments starts automatic installation: it executes the complete non-mutating preflight, displays the installation plan and applies changes without a confirmation prompt. `--dry-run` runs the same preflight and exits without applying anything. This checks the manifests and required source files, validates package availability, and runs every deployment bundle in plan-only mode.

After the preflight passes, the unattended installer:

1. Captures a private pre-change Pacman package inventory and creates a private phase journal.
2. Disables enabled Arch testing repositories (with a one-time `.ouroboros-backup` beside each modified Pacman config), upgrades Arch, and installs the official-repository base manifest, including ACL utilities required by the SDDM wallpaper snapshot helper and the Thunar archive integration (`thunar-archive-plugin`, `xarchiver`, and `unzip`) for right-click **Extract Here** and **Extract To…** actions on fresh installations.
3. Installs the entire fixed application manifest: 15 applications, with official Arch packages preferred and Flathub used only for the three declared fallbacks. AUR is not used. Ouroboros selects base and native application packages only through explicitly qualified official Arch repository targets; Pacman's full-system upgrade still honors the repositories configured on the host.
4. Configures Wake-on-LAN and discovers every eligible attached data filesystem, adding UUID-based persistent mounts to `/etc/fstab`.
5. Enables NetworkManager, Bluetooth and SDDM for boot, and selects `graphical.target` as the default systemd boot target so the display manager is reached on boot.
6. Deploys the managed Hyprland Lua desktop configuration with a 1.25 fallback scale and startup-time display mode selection. Hyprland applies monitor modes from its Lua configuration; Ouroboros uses the `highrr` rule at compositor startup instead of attempting the removed legacy `hyprctl keyword monitor` runtime interface. On the validated AOC Q27G2SG4, the physical output remains 2560×1440 at 155 Hz and the 1.25 scale produces a 2048×1152 logical desktop. Saved Hyprland Studio monitor profiles take precedence and are preserved. XWayland clients use `force_zero_scaling = true` to avoid fractional compositor upscaling; older XWayland desktop applications may look smaller. Existing SDL Wayland mode-emulation and scale-to-display hints remain enabled so compatible games can expose and request physical display modes. The same deployment includes default keyboard shortcuts, media keys, window management, workspace rules, startup applications and Power Menu binding.
7. Installs the bundled GTK4 Image Viewer with its application-menu and image-file launcher; it displays original pixel dimensions and does not add a package-manifest record.
8. Installs the read-only GTK4 Control Center with its offline Quick Start guide.
9. Installs the restricted SDDM settings helper, Polkit policy and Ouroboros Glass greeter theme. On first install, it creates /etc/sddm.conf.d/90-ouroboros.conf to select Ouroboros Glass; an existing drop-in is preserved so Login Screen preferences survive reinstalls. The greeter uses a normalized PNG wallpaper, crest, validated accent and 30px XCursor snapshot in /var/lib/sddm/ouroboros. The background, crest and accent snapshots refresh on every wallpaper change, so the login screen remains synchronized before the next greeter start without relying on the data SSD. It does not change authentication policy, enable autologin or restart SDDM during the active session. If /usr/libexec is absent (permitted on Arch), the installer creates it as a root-owned 0755 directory after validating /usr; an existing symlink or unsafe directory is rejected.
10. Deploys the Settings application and its Appearance, Network, Waybar, Hyprland, Keybindings, Audio, Notifications, Login Screen and Updates sections.
11. Installs the Power Menu application and launcher.
12. Installs the Wallpapers application, wallpaper daemon/restore/rotation units, and wallpaper-derived accent portal. On first graphical login, an existing Wallpapers Sun folder on the SSD is detected and activated automatically when present; otherwise the Wallpapers app offers the local folder picker.
13. Deploys the Waybar defaults and themes, wallpaper-linked GTK/Qt/Fuzzel/SwayNC/Hyprland accent integration, the managed Zsh configuration and built-in prompt theme. Waybar's launcher, power, workspace, media, system, network, audio, notification and update glyphs use dedicated wallpaper-recolored Arcana SVGs regardless of the selected panel surface style. The wallpaper, Waybar and awww user services are sandboxed with no-new-privileges, kernel protections, private temporary directories, restrictive umasks and task limits. The installer refreshes the already-approved sudo credential interactively, then updates the current user's login shell through a non-interactive privileged chsh call so PAM prompts cannot be hidden inside a captured subprocess.

The full installer does not require separate manual commands to install or deploy Settings, keybindings, applications, Power Menu, Wallpapers, Image Viewer, wallpaper services, Control Center or the SDDM helper. These are all included in the one `install.sh` apply path.\n\n## First session

The default desktop scale is 125%. On the validated 2560×1440 AOC display this gives a 2048×1152 logical workspace while preserving 2560×1440 at 155 Hz as the physical output mode. A saved per-monitor Hyprland Studio profile takes precedence. Games that use XWayland are left at 1:1 compositor scale; compatible SDL Wayland games retain native-mode emulation. This does not guarantee every Proton or non-SDL title exposes every physical mode.

After installation, reboot when convenient to start the configured graphical session. The installer does not reboot automatically. On Hyprland startup, display modes are detected from the active compositor inventory rather than from a hardcoded monitor model or DisplayPort connector.

After installation, all eligible supported data filesystems detected during setup are mounted below `/mnt` and persist across boots, including every Kingston SA400 model and every filesystem type supported by the installer. Mountpoints are derived from filesystem labels when available, preserving spaces (so `SSD SATA` maps to `/mnt/SSD SATA`), or from UUIDs when no usable label exists. On the first Hyprland login, a single ordered session initializer configures or restores wallpapers, synchronizes the saved appearance and wallpaper accents, applies the monitor profile, and only then starts Waybar with explicit `config.jsonc` and `style.css` paths under a supervised systemd user service. If the SSD is still mounted at `/run/media/<user>/<volume>`, that local `Wallpapers Sun` directory is also checked. A missing disk never causes saved wallpaper preferences to be rewritten or paused. Startup diagnostics are written to `~/.local/state/ouroboros/session-startup.log`. It waits briefly for the SSD mount before looking for `Wallpapers Sun` at `/mnt/SSD SATA/Wallpapers Sun` or `/mnt/SSD-SATA/Wallpapers Sun`; when found, it selects the folder, applies the first image and starts random 15-minute rotation. Existing wallpaper preferences are never replaced. Waybar/Fuzzel surfaces use 60% glass opacity; Hyprland windows default to 95% active and 90% inactive opacity. The account uses Zsh with the built-in two-line Git-aware prompt theme and Fastfetch. When no known folder is available, open **Wallpapers** and choose a local image folder. Ouroboros does not silently download or import images from the internet.

Open **Settings** to customize the desktop. Supported changes apply immediately. The Keybindings page can edit and validate shortcut combinations, and Hyprland Studio/Waybar Studio retain the preferences you choose. The Control Center is read-only and provides status and an offline Quick Start guide.

## Physical validation runner

A self-hosted runner is optional and is not installed by the desktop installer. To validate the real Hyprland session, graphics mode, Waybar, PipeWire/WirePlumber and local wallpaper state, follow the [Physical Arch runner setup and security guide](qa/physical-runner.md). The persistent runner is restricted to trusted `main` pushes and manual runs; pull requests remain on disposable GitHub-hosted CI.

## Application source policy

The fixed list is in `manifests/applications.toml`; every entry is installed on every normal installation. Native packages are pinned to official `core`, `extra` and `multilib` repositories. Only explicitly declared fallback applications use the canonical Flathub remote. The installer automatically disables Arch testing repositories before the system upgrade, preserving a `.ouroboros-backup` of each changed Pacman configuration file. It refuses AUR package sources and unrelated unapproved Pacman repositories, and does not silently widen Flatpak permissions. Ouroboros package targets are explicitly qualified to official Arch repositories.

## Storage and safety boundaries

- The installer does not partition, format, repair or resize disks, even in automatic mode.
- All eligible supported data filesystems visible during installation are discovered and mounted below `/mnt`, including Kingston SA400 devices regardless of model; UUID-based `/etc/fstab` entries make them persistent at boot.
- Root, boot, EFI and swap volumes remain managed by Arch. Locked encrypted containers, unformatted partitions and unsupported filesystems are skipped.
- No disk is excluded by device model. Supported existing Kingston SA400 filesystems are mounted like other data volumes; a usable `SSD SATA` label maps to `/mnt/SSD SATA`.
- New data-volume fstab entries use filesystem-check pass `0`; automatic filesystem checks and repairs are not scheduled.
- Hyprland configuration deployment is performed through a dedicated snapshot-and-rollback transaction.
- Package, Flatpak, service and mount changes are journaled but are not automatically rolled back after a failed later phase.
- The SDDM helper writes only its narrow managed theme/settings files and never changes autologin or authentication policy. The installer selects Ouroboros Glass only when the managed drop-in is absent, and preserves it on reinstall.
- No automatic reboot is performed.

## Backup and recovery scope

The backup tool covers only the project-managed Hyprland Lua configuration and verifies snapshots before restore. A restore preview is plan-only unless the explicit `--apply` argument is supplied. This is not a whole-system backup or rollback system and does not restore package databases, arbitrary application data, system services, mounts, boot state, or external disks.

## Troubleshooting

**The preflight stops.** No system-change stage has started. Keep the checkout and the error output; correct the reported missing package/source and rerun the preflight.

**A transaction stops after package or service changes.** Keep the checkout and the private transaction journal. Earlier package, Flatpak, service or mount changes may remain. Do not assume automatic rollback or repeatedly rerun the installer without checking the recorded failed phase.

**A previous 1.1.8 installation stopped after package setup but before Settings and Waybar deployment.** The current unified installer can be rerun on that Arch installation to complete the missing desktop deployment; another Arch OS reinstall is not required. Run the read-only preflight first, then start the normal installer from the desktop user's terminal.

**The SDDM helper reports that setfacl is missing.** Confirm the base manifest installed the official Arch `acl` package, then rerun the normal installer flow.

**The storage preflight reports Permission denied for `/etc/fstab`.** A previous 1.1.8 storage run may have replaced `/etc/fstab` with a temporary file's restrictive permissions. Restore the normal root-owned readable mode without changing its contents using `sudo chmod 0644 /etc/fstab`, then rerun the read-only preflight.

**The wallpaper does not appear.** Check `~/.local/state/ouroboros/session-startup.log` first. The startup routine waits up to 60 seconds for known SSD folders and checks the current user's `/run/media` mount; it preserves preferences if the drive remains unavailable. **Waybar does not appear.** Check `systemctl --user status arch-hyprland-waybar.service` and `journalctl --user -u arch-hyprland-waybar.service -b`.

**A custom configuration is preserved.** Waybar merges managed modules while preserving user module order and supported custom configuration. Hyprland configuration has a dated backup before the managed file is replaced. Review the printed backup paths before restoring.

**Desktop and game display scaling.** The default desktop scale is 1.25 while the physical monitor mode remains unchanged. XWayland uses `force_zero_scaling = true` so X11 clients are not enlarged by the compositor; legacy XWayland desktop apps can consequently appear smaller. Native Wayland applications remain responsible for DPI-aware rendering. The existing SDL hints expose physical display modes and request one-to-one output for non-DPI-aware SDL Wayland windows. This is strongest for compatible SDL 3.2+ clients; Windows/Proton and non-SDL games may use different display paths, so a universal per-title guarantee is not possible. Saved Hyprland Studio monitor profiles are not overwritten.

**Applications do not consistently use the monitor’s native resolution.** Ouroboros manages compatibility at the Hyprland session level instead of assigning a resolution to every application. GTK 3/4 prefers native Wayland through `GDK_BACKEND=wayland,x11`, with X11 retained as a fallback. The ordered session initializer imports the allowlisted Wayland/toolkit variables into both the systemd user manager and D-Bus activation environment, so applications started directly, by user services or through D-Bus can inherit them. Qt keeps its automatic platform selection for the Wayland session; Ouroboros deliberately does not set `QT_SCALE_FACTOR`, `GDK_SCALE` or force a Qt platform. Their own Wayland-aware scaling remains in control. Wine/Proton retains its default backend selection and XWayland compatibility; Ouroboros does not globally force its opt-in Wayland driver or unset `DISPLAY`.

**SDL game resolution.** The managed Hyprland profile sets `SDL_VIDEO_DRIVER=wayland,x11`, `SDL_VIDEO_WAYLAND_MODE_EMULATION=1` and `SDL_VIDEO_WAYLAND_SCALE_TO_DISPLAY=1`. The first two SDL3 settings prefer Wayland and expose emulated display modes; SDL2 uses the legacy `SDL_VIDEODRIVER` spelling for backend selection and recognizes the mode-emulation hint, but not SDL3's scale-to-display hint. The three-hint setup is therefore strongest for SDL 3.2.0 or newer. The scale-to-display hint affects only SDL Wayland windows that are not DPI-aware and can cause imprecise positioning, cursor behavior or unexpectedly small windows in some layouts; verify each legacy title. A compatible native Linux SDL game launched through Steam, Heroic, Lutris or directly can inherit the same session settings, subject to launcher/sandbox filtering. Windows/Proton games and games using non-SDL frameworks are not guaranteed to honor these SDL hints. On the owner's workstation, Counter-Strike 2 exposed 2560×1440 while the monitor remained at 2560×1440 / 155 Hz and Hyprland scale 1.25. No Gamescope or per-game launch option was used.

## Optional acceptance evidence

The read-only post-install package/source checker is:

```bash
python scripts/ci/host_m1_complete_acceptance.py
```

This is QA evidence, not a required installation or feature-deployment step. Application runtime, physical hardware and visual acceptance are documented separately in the QA records.
