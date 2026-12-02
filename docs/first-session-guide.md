# Ouroboros — First-session guide

This guide is also available offline in **Control Center → Quick Start**.

## 1. Personalize the desktop

Open **Settings** from the application menu.

- **Appearance** controls the global System, Light or Dark preference.
- **Waybar** configures panel modules, layout, typography and neutral surface style.
- **Hyprland** exposes the currently supported layout, gaps, borders, rounding, opacity and motion controls.
- **Audio** selects playback and microphone devices and stores friendly names.
- **Notifications** configures supported SwayNC presentation.
- **Updates** checks Ouroboros, Arch and Flathub versions. It is read-only and does not apply upgrades.

## 2. Choose wallpapers

Open **Wallpapers**, select a local image folder and choose sequential or random rotation. The normal interval is **15 minutes**. Each manual or timed change extracts a fresh palette from the incoming image and updates supported consumers. The global Light/Dark choice stays selected.

The palette is tied to the active image. Apps with their own theme engines may ignore system accent settings. When an image has no eligible chromatic accent, the desktop uses an explicitly marked grayscale fallback.

## 3. Learn the keyboard shortcuts

Open the shortcut reference in **Settings** and search by key, action or category. It lists the 32 shortcuts shipped with the current profile. The reference is read-only.

## 4. Capture screenshots

| Shortcut | Action |
|---|---|
| `Print` (Print Screen) | Capture the active monitor |
| `Super + Print` (Print Screen) | Capture the active window |
| `Super + Shift + Print` (Print Screen) | Select a region |

Hyprshot saves captures in Pictures and copies them to the clipboard. The Hyprland 0.55 Lua keysym is case-sensitive: use `Print`, not `PRINT`.

## 5. Check the workstation

**Control Center** is intentionally read-only. Its Overview, Quick Start, Desktop, Hardware, System Manager and Recovery pages display status and help; `Ctrl + R` refreshes the report. It does not install packages, modify services, mount disks or run privileged actions.

## 6. Create a configuration snapshot

Before experimenting with the managed Hyprland configuration, create a verified snapshot:

```bash
python scripts/maintenance/backup-recovery.py create
```

The current backup scope is deliberately narrow: it covers only the project-managed Hyprland Lua configuration. It is not a whole-system backup and does not restore packages, services, boot settings, application data or external drives.

A restore command is plan-only by default. Actual restoration requires the explicit `--apply` flag and creates a safety snapshot of the current file first. Do not use `sudo` for this tool.

## Compatibility note

Ouroboros is the user-facing project name. Existing repository, application, service and data-directory identifiers retain their historical `arch-hyprland-desktop` names where changing them could break an installed workstation.
