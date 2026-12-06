# Wallpaper-derived accent coverage

## One palette follows the active wallpaper

Every successful wallpaper change derives a palette from a bounded 64×64 image sample. Eligible accent families are red, green, blue and purple; yellow, orange and brown are deliberately excluded. Images without an eligible chromatic accent receive a restrained grayscale accent derived from that image's luminance.

The wallpaper image and rotation state are committed first. Palette extraction and consumer publication run afterward as a separate best-effort phase. A user-edited Waybar stylesheet is preserved independently and cannot roll back the GTK/Qt appearance update; Waybar alone is reported as skipped until the stylesheet is reconciled. A decoder error, unavailable service or damaged theme cannot roll back a successfully changed wallpaper or prevent the remaining consumers from updating. The operation is serialized across the timer and UI so two rotations cannot interleave their palette writes. Failures are recorded in the wallpaper preference's `last_error` field and printed to the session log.

## Obsidian widget theme

Ouroboros-Obsidian is a real GTK theme, not an Adwaita recolor or a small user-CSS accent patch. The deployer installs separate GTK 3 and GTK 4 light/dark stylesheets under both the XDG theme directory ($XDG_DATA_HOME/themes/Ouroboros-Obsidian) and the legacy ~/.themes/Ouroboros-Obsidian location, selects that theme in GSettings and both GTK settings.ini files, and retains the Arcana icon and cursor choices. Flatpak receives read-only access to this one theme directory; no broad home-directory permission is granted.

Wallpaper-derived CSS overrides only named accent, selection and focus roles. The theme's obsidian, silver and light-mode surfaces remain stable, so wallpaper rotation cannot repaint whole widgets or introduce a competing palette. Settings deployment preserves other GTK settings and makes a dated backup before taking ownership of an existing Waybar stylesheet. Saved Waybar Studio preferences remain authoritative.

GTK applications already open when the theme changes may need to be restarted; a new login is not required. Applications that ship their own controls or opt out of system theming remain outside toolkit styling.

## Consumers

| Component | Wallpaper-derived roles | Update behavior |
|---|---|---|
| GTK 3 and GTK 4 | Obsidian widget theme for windows, headers, buttons, entries, menus, lists, popovers, switches, scales and scrollbars; wallpaper accent, selection, focus, suggested actions and progress | Versioned GTK 3/4 assets are installed in XDG and legacy theme roots; managed accent CSS is atomically written. Already-open apps may need restarting |
| Qt 5 and Qt 6 | Highlight and accent palette roles | Generated palette files are atomically written; already-open apps may need restarting |
| Waybar | Workspaces, module accents, launcher, borders and surfaces | Only changed CSS is published; running Waybar receives its CSS-reload signal, never a process restart |
| Fuzzel | Prompt, match, selection and border | Config is updated for the next launch |
| SwayNC | Notification cards and notification center | CSS-only reload, and only when its generated stylesheet changes |
| Hyprland | Active and inactive window borders | Lua provider receives a targeted live `hyprctl eval` config merge; no compositor reload |
| Kitty | Cursor, selection, URL, ANSI accent slots and active tab | Managed include is updated for the next Kitty launch |
| XDG Desktop Portal Settings | `org.freedesktop.appearance/accent-color` | User-session Ouroboros backend observes the saved palette and emits `SettingChanged`; portal-aware apps can update live |
| Arcana icons | Application, MIME, folder, device, status, action, category and emblem artwork | Original SVG templates are retained; unchanged files are skipped and icon caches refresh only when needed |
| Master heraldic crest | Crimson/wallpaper-derived ornamental details | Recolored from its immutable SVG template |
| Ouroboros Cursor | Pointer, sword-selection, idle, drag, resize and other sword glyphs | Hyprcursor SVGs and 30/60 px XCursor binaries are rebuilt from immutable sources; duplicate XCursor shapes share one render; Hyprland refreshes only its cursor manager with `hyprctl setcursor` |

The Hyprland runtime update uses its Lua configuration interface. The cursor update uses the dedicated cursor-manager command. Neither operation reloads the compositor configuration or restarts Hyprland. Waybar and SwayNC are asked to reload only their stylesheets, not restarted.

Cursor and icon theme names remain stable, and the 30 px / 60 px cursor sizing remains unchanged. Palette signatures are normalized to the hue and saturation that actually affect the artwork. Repeated wallpapers with the same effective accent therefore produce no cursor rebuild, file rewrite or service reload.

## Failure handling and recovery

Each consumer is attempted independently. The palette JSON is saved before consumer updates so that a later session can retry from the active wallpaper. Theme assets use immutable templates and atomic per-file writes; cursor theme copies are staged and replaced transactionally. The wallpaper operation lock serializes the timer, manual navigation, session restore and explicit accent refresh.

After an asset deployment, the current wallpaper's accent can be reapplied without changing the wallpaper:

```bash
python ~/.local/lib/arch-hyprland-desktop/settings/current/scripts/wallpaper/engine.py --refresh-palette
```

A fresh session automatically restores the wallpaper-derived accent. GTK/Qt applications and Kitty that were already open may need to be restarted to read their updated files. Applications that ship a fixed palette, draw their own controls, ignore toolkit styling, or do not consume the relevant theme APIs may continue using their own colors. The project does not inject styles into proprietary clients or patch application binaries.

The wallpaper accent portal is also part of the live pipeline. Ouroboros's user-session Settings backend reads the saved palette and emits the standard `org.freedesktop.appearance/accent-color` `SettingChanged` signal when it changes. Portal-aware applications can therefore follow the wallpaper accent without being patched. The property is read-only to ordinary client applications; the Ouroboros backend is the trusted publisher.
