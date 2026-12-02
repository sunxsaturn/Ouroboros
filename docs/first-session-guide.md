# Ouroboros — First-session guide

This guide is also available offline in **Control Center → Quick Start**.

## 1. Personalize the desktop

Open **Settings** from the application menu.

- **Appearance** controls the global System, Light or Dark preference.
- **Waybar** configures panel modules, layout, typography and neutral surface style.
- **Hyprland** exposes the currently supported layout, gaps, borders, rounding, opacity and motion controls.
- **Audio** selects playback and microphone endpoints using QPWGraph names, and enables/disables physical cards through WirePlumber profiles. Settings remembers each card's last active profile for re-enabling.
- **Notifications** configures supported SwayNC presentation.
- **Login Screen** selects installed SDDM themes, previews them in test mode, and configures validated fonts/cursors plus optional theme-supported backgrounds. Apply asks for administrator authentication; changes wait until the next greeter start.
- **Updates** checks Ouroboros, Arch and Flathub versions. It is read-only and does not apply upgrades.

### Enable the Login Screen editor on an existing installation

The full Ouroboros installer adds the restricted SDDM helper automatically. On an existing installation, run the following once from your repository clone:

```bash
sudo bash scripts/install/install-sddm-helper.sh --apply
```

This installs a root-owned helper and its Polkit policy; it does not change SDDM configuration or restart the login manager. Theme changes are applied later from Settings → Login Screen.

## 2. Choose wallpapers

Open **Wallpapers**, select a local image folder and choose sequential or random rotation. The normal interval is **15 minutes**. Each manual or timed change extracts a fresh palette from the incoming image and updates supported consumers. The global Light/Dark choice stays selected.

The palette is tied to the active image. Apps with their own theme engines may ignore system accent settings. When an image has no eligible chromatic accent, the desktop uses an explicitly marked grayscale fallback.

## 3. Use Zsh

Zsh is included in the official base-package manifest. Start it in a terminal with `zsh`. The project does not silently replace your login shell; when you decide to make Zsh the default, verify `/usr/bin/zsh` is listed in `/etc/shells`, then use `chsh -s /usr/bin/zsh` and sign in again. Existing Bash startup files are left untouched.

## 4. Move and arrange windows

Hold **Super** and drag a window with the **left mouse button** to move it within the current workspace. Hold **Super** and drag with the **right mouse button** to resize it. These actions let you arrange windows without changing workspaces. The drag threshold is 10 pixels to avoid accidental movement from small pointer motion.

## 5. Learn the keyboard and mouse controls

Open the reference in **Settings → Hyprland → Keyboard and mouse controls** and search by key, action or category. It lists 32 keyboard shortcuts and two mouse gestures. The reference is read-only.

## 6. Capture screenshots

| Shortcut | Action |
|---|---|
| `Print` (Print Screen) | Capture the active monitor |
| `Super + Print` (Print Screen) | Capture the active window |
| `Super + Shift + Print` (Print Screen) | Select a region |

Hyprshot saves captures in Pictures and copies them to the clipboard. Hyprland 0.55 documents the Lua keysym as `Print`; do not use `PRINT`.

## 7. Check the workstation

**Control Center** is intentionally read-only. Its Overview, Quick Start, Desktop, Hardware, System Manager and Recovery pages display status and help; `Ctrl + R` refreshes the report. It does not install packages, modify services, mount disks or run privileged actions.

## 8. Create a configuration snapshot

Before experimenting with the managed Hyprland configuration, create a verified snapshot:

```bash
python scripts/maintenance/backup-recovery.py create
```

The current backup scope is deliberately narrow: it covers only the project-managed Hyprland Lua configuration. It is not a whole-system backup and does not restore packages, services, boot settings, application data or external drives.

A restore command is plan-only by default. Actual restoration requires the explicit `--apply` flag and creates a safety snapshot of the current file first. Do not use `sudo` for this tool.

## Compatibility note

Ouroboros is the user-facing project name. Existing repository, application, service and data-directory identifiers retain their historical `arch-hyprland-desktop` names where changing them could break an installed workstation.
