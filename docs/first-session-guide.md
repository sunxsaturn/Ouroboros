# Ouroboros — First-session guide

This guide is also available offline in **Control Center → Quick Start**.

## 1. Personalize the desktop

The default Hyprland desktop scale is **125%**. On the validated 2560×1440 display this gives a 2048×1152 logical workspace while retaining the physical 2560×1440 / 155 Hz output mode. A saved per-monitor Hyprland Studio profile takes precedence. XWayland clients stay at 1:1 compositor scale to avoid fractional upscaling; older XWayland desktop apps may appear smaller. Compatible SDL Wayland games retain native-mode emulation, although Windows/Proton and non-SDL games are not guaranteed to honor those SDL hints.

Open **Settings** from the application menu.

- **Appearance** controls the global System, Light or Dark preference and applies selection immediately.
- **Network** displays NetworkManager devices, Wi-Fi radio, access points and saved profiles. It edits a profile name/SSID, IPv6 method, and Ethernet speed negotiation, manual speed and duplex. Choose **All NetworkManager options…** to open NetworkManager's full connection editor for DNS, routes, 802.1X, VPN and every other profile property. Passwords and secrets remain in NetworkManager.
- **Waybar** configures panel modules, layout, typography and neutral surface style. The clock is the only text module and uses a large 24 px date/time display; every other shipped module stays icon-only, with details in tooltips. Choose Capsule, Minimal, Flat, Translucent, Islands, Outline or Compact; the preview follows your selection and the running bar updates immediately. Existing module order and custom modules are preserved when changing visual styles. The small Updates glyph opens Settings directly on **Updates**.
- **Hyprland** exposes the currently supported layout, gaps, borders, rounding, opacity and motion controls. Each selection is applied immediately and verified; failed changes roll back.
- **Audio** selects playback and microphone endpoints using QPWGraph names, and enables/disables physical cards through WirePlumber profiles. Default-device selection applies immediately. Settings remembers each card's last active profile for re-enabling. In Waybar, click the power glyph to open the native Power Menu. Left-click the audio glyph for a compact slider panel with continuous 0–100% control for each playback endpoint and microphone, plus mute switches. Scroll remains a quick five-percent playback adjustment; right-click opens the default-device selector.
- **Notifications** configures supported SwayNC presentation; styling changes are saved and reloaded immediately.
- **Login Screen** includes **Ouroboros Glass**, a translucent greeter theme. Choose **Use current desktop wallpaper for the login screen** to copy the current image to a root-owned boot-safe snapshot used by SDDM at startup. The username and password fields are translucent. Theme and wallpaper changes are authorized through Polkit and take effect at the next greeter start; the running session and authentication policy are untouched. Re-select the current wallpaper after changing it to refresh the login-screen snapshot.
- **Updates** checks Ouroboros, Arch and Flathub versions. It is read-only and does not apply upgrades.

### Existing installations only — Login Screen helper

A clean installation through `install.sh` already installs the restricted SDDM helper, Polkit policy and Ouroboros Glass theme. No extra command is needed. This manual step is only for an older existing installation that was not created or updated by the full installer. Run it once from your repository clone:

```bash
sudo bash scripts/install/install-sddm-helper.sh --apply
```

This installs a root-owned helper and its Polkit policy; it does not change SDDM configuration or restart the login manager. Theme changes are applied later from Settings → Login Screen.

### Extract ZIP archives in Thunar

Right-click a `.zip` file and choose **Extract Here** to unpack it in the current folder, or **Extract To…** to choose a destination. Both actions are available on fresh installations through the required Thunar archive packages.

## 2. Choose wallpapers

Open **Wallpapers**, select a local image folder and choose sequential or random rotation. The normal interval is **15 minutes**. On first login the ordered initializer waits briefly for the SSD mount, restores or selects the local library, synchronizes the wallpaper accent palette and launches Waybar only after its final stylesheet is ready. Each manual or timed change extracts a fresh palette from the incoming image and updates supported consumers. The global Light/Dark choice stays selected.

The palette is tied to the active image. Apps with their own theme engines may ignore system accent settings. When an image has no eligible chromatic accent, the desktop uses an explicitly marked grayscale fallback.

## 3. Use Zsh

The normal Ouroboros deployment adds or updates only the marked managed block in `~/.zshrc`, preserving your other terminal customizations and backing up the original. The built-in theme provides a two-line blue/cyan prompt, a magenta Git branch indicator, red error status and Fastfetch; it needs no external framework or network downloads. The installer installs the `shadow` package for `chsh`, verifies that Zsh is allowed by `/etc/shells`, and makes Zsh your default login shell. Run the deployment from a real terminal so your system can request account authentication if needed. Open a new terminal or sign out and back in to activate the new login shell. Verify with `printf '%s\\n' "$SHELL"` and `echo "$ZSH_VERSION"`. Existing Bash startup files are left untouched.

## 4. Move and arrange windows

Hold **Super** and drag a window with the **left mouse button** to move it within the current workspace. Hold **Super** and drag with the **right mouse button** to resize it. These actions let you arrange windows without changing workspaces. The drag threshold is 10 pixels to avoid accidental movement from small pointer motion.

## 5. Learn the keyboard and mouse controls

Open **Settings → Keybindings** and search by key, action or category. Each shortcut has an editable field: type a combination such as `SUPER + CTRL + T` and press Enter. Ouroboros rejects duplicates and unsupported keys, saves a dated backup and reloads Hyprland; test the new shortcut in your session. A failed reload restores the previous configuration.

The installed defaults are:

| Shortcut | Action |
|---|---|
| `Super + Enter` | Open Kitty terminal |
| `Super + D` | Open Fuzzel app launcher |
| `Super + R` | Open Firefox |
| `Super + Q` | Close the active window |
| `Super + Shift + X` | Open the graphical session and power menu |
| `Fn + F11` / `Fn + F10` | Volume up / down |
| `Fn + F9` | Mute / unmute |
| `Fn + F7` | Play / pause |
| `Fn + F6` / `Fn + F8` | Previous / next track |

Fn-row bindings use standard XF86 media keysyms. The keyboard firmware must emit those media events when the Fn combination is pressed; if they do not respond, check Fn-lock mode. `wev` can show the key event emitted by the keyboard.

### Applications started with the desktop

The session starts EasyEffects in hidden service mode, Discord via its official Flathub app, Steam in tray-only mode, Firefox and Spotify. Firefox and Spotify are assigned to workspace 1. Discord and Steam are assigned to workspace 2 silently and are prevented from taking initial focus.

## Graphical session and power menu

Click the **power icon** at the right side of Waybar, or press **Super + Shift + X**, to open the native Ouroboros power menu. The Waybar module follows the current theme and opens the same GTK4 application; it does not duplicate the power actions. It offers Lock, Log out, Suspend, Reboot, Shut down and Cancel. Session-ending and power actions require confirmation. Its GTK4 accent colors are read from the current wallpaper palette and follow the existing exclusion of yellow, orange and brown. It is also available as **Power Menu** in the application launcher.

## 6. Capture screenshots

| Shortcut | Action |
|---|---|
| `Print` (Print Screen) | Capture the active monitor |
| `Super + Print` (Print Screen) | Capture the active window |
| `Super + Shift + Print` (Print Screen) | Select a region |

Hyprshot saves captures in Pictures and copies them to the clipboard. Hyprland 0.55 documents the Lua keysym as `Print`; do not use `PRINT`.

## Image Viewer

Open **Image Viewer** from the application launcher, or simply open any image inside a folder in Thunar. The viewer automatically finds the supported image files in that same folder, keeps the image you opened selected, and enables **Previous**/**Next** to browse the folder in natural filename order (1, 2, 10). It skips non-image files and does not scan subfolders, so you do not need to select every image manually. The footer displays the image's original width and height in pixels, independent of its on-screen size. To remove an image, choose **Move to Trash** and confirm; the file goes to your desktop Trash and can be restored. Ouroboros does not permanently delete images from this viewer.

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
