# Wallpaper-derived accent coverage

## One accurate wallpaper accent

Every successful wallpaper change derives its palette from a bounded 128×128 decode, sampled at up to roughly 96×96 pixel positions. Eligible red, green, blue and purple hue families are grouped and ranked using both visible pixel coverage and chroma. A secondary accent is used only when its family has a meaningful share of the dominant color signal; otherwise both roles use the same image-derived hue. Yellow, orange and brown are excluded. Images with no eligible chromatic pixels receive neutral silver/gray accents derived from that image's average luminance.

The active appearance is always Obsidian Dark. The palette's surface tint, border, focus and foreground tokens are computed for dark surfaces, with contrast checks for text and vector artwork. Wallpaper changes never switch the appearance mode.

The wallpaper image and rotation state are committed first. Palette extraction and consumer publication run afterward as a separate best-effort phase. A user-edited Waybar stylesheet is preserved outside the managed block; the managed Arcana artwork and palette block is synchronized in the one active stylesheet. A decoder error, unavailable service or damaged theme cannot roll back a successfully changed wallpaper or prevent the remaining consumers from updating. The operation is serialized across the timer and UI so two rotations cannot interleave their palette writes. Failures are recorded in the wallpaper preference's `last_error` field and printed to the session log.

## Obsidian widget theme

Ouroboros-Obsidian is a real GTK theme, not an Adwaita recolor or a small user-CSS accent patch. The deployer installs one dark GTK 3 and GTK 4 visual style under both the XDG theme directory (`$XDG_DATA_HOME/themes/Ouroboros-Obsidian`) and the legacy `~/.themes/Ouroboros-Obsidian` location. GTK's `gtk.css` and `gtk-dark.css` entrypoints use the same dark palette for compatibility; there is no light stylesheet. The theme is selected in GSettings and both GTK `settings.ini` files, alongside Arcana icons and the cursor theme. Flatpak receives read-only access to this one theme directory; no broad home-directory permission is granted.

Wallpaper-derived CSS overrides only named accent, selection and focus roles. Obsidian-black surfaces, silver linework and readable foregrounds remain stable, so wallpaper rotation cannot repaint whole widgets or introduce a competing surface palette. Settings deployment preserves other GTK settings, backs up user-owned Waybar files and removes obsolete light/dark Waybar stylesheet variants after the unified dark stylesheet is published.

GTK applications already open when the theme changes may need to be restarted; a new login is not required. Applications that ship their own controls or opt out of system theming remain outside toolkit styling.

## Consumers

| Component | Wallpaper-derived roles | Update behavior |
|---|---|---|
| GTK 3 and GTK 4 | Obsidian dark widgets; wallpaper accent, selection, focus, suggested actions and progress | Dark theme assets are installed in XDG and legacy theme roots; managed accent CSS is atomically written |
| Qt 5 and Qt 6 | Highlight and accent palette roles | Dark palette files are atomically written; already-open apps may need restarting |
| Waybar | Workspaces, module accents, launcher, borders and surfaces | One dark stylesheet; only changed CSS is published and running Waybar receives its CSS-reload signal |
| Fuzzel | Prompt, match, selection and border | Dark config is updated for the next launch |
| SwayNC | Notification cards and notification center | CSS-only reload, and only when its generated stylesheet changes |
| Hyprland | Active and inactive window borders | Lua provider receives a targeted live `hyprctl eval` config merge; no compositor reload |
| Kitty | Cursor, selection, URL, ANSI accent slots and active tab | Managed include is updated for the next Kitty launch |
| XDG Desktop Portal Settings | `org.freedesktop.appearance/accent-color` | User-session Ouroboros backend emits `SettingChanged` when the saved palette changes |
| Arcana icons | Application, MIME, folder, device, status, action, category and emblem artwork | Original SVG templates are retained; unchanged files are skipped and icon caches refresh only when needed |
| Master heraldic crest | Crimson/wallpaper-derived ornamental details | Recolored from its immutable SVG template |
| Cursor theme | Pointer, selection, idle, drag, resize and other cursor roles | Cursor SVG artwork retains its original source colors and is not recolored during wallpaper rotation; the cursor theme is refreshed independently |

The Hyprland runtime update uses its Lua configuration interface. Waybar and SwayNC are asked to reload only their stylesheets, not restarted. Cursor artwork is independent from the wallpaper accent, so wallpaper changes cannot alter its original colors or trigger unnecessary cursor rebuilds.

## Failure handling and recovery

Each consumer is attempted independently. The palette JSON is saved before consumer updates so that a later session can retry from the active wallpaper. Icon assets use immutable templates and atomic per-file writes; wallpaper publication never edits the source wallpaper. The wallpaper operation lock serializes the timer, manual navigation, session restore and explicit accent refresh.

After an asset deployment, the current wallpaper's accent can be reapplied without changing the wallpaper:

```bash
python ~/.local/lib/arch-hyprland-desktop/settings/current/scripts/wallpaper/engine.py --refresh-palette
```

A fresh session automatically restores the wallpaper-derived accent. GTK/Qt applications and Kitty that were already open may need to be restarted to read their updated files. Applications that ship a fixed palette, draw their own controls, ignore toolkit styling, or do not consume the relevant theme APIs may continue using their own colors. The project does not inject styles into proprietary clients or patch application binaries.

The wallpaper accent portal is also part of the live pipeline. Ouroboros's user-session Settings backend reads the saved palette and emits the standard `org.freedesktop.appearance/accent-color` `SettingChanged` signal when it changes. Portal-aware applications can therefore follow the wallpaper accent without being patched.
