# Stable desktop accent coverage

## One persistent appearance palette

The Ouroboros desktop keeps its saved Obsidian appearance palette independent from the active wallpaper. Manual wallpaper selection, timed rotation, previous/next navigation and session restoration change only the wallpaper image and rotation metadata.

A wallpaper transition must not extract a new accent, rewrite toolkit stylesheets, regenerate icon colors, refresh icon caches, emit portal accent notifications, or reload Waybar, SwayNC or Hyprland. This is deliberate: repeatedly mutating several live desktop components during a wallpaper fade caused visible redraws and instability.

The saved palette remains available to applications through the standard XDG Desktop Portal Settings interface at `org.freedesktop.appearance/accent-color`. The portal reports the last persisted appearance accent. It does not emit `SettingChanged` just because the wallpaper image changes.

## Existing direct integrations

The appearance deployer can write the saved accent into the following project-managed surfaces as part of an explicit appearance update:

| Component | Integration | Theme roles |
|---|---|---|
| GTK 3 and GTK 4 | Managed accent CSS | Buttons, focus, selection and progress |
| Qt 5 and Qt 6 | qt5ct/qt6ct generated palettes | Highlight and accent roles where supported |
| Waybar | Generated stylesheet | Workspace, audio, focus and module accents |
| Fuzzel | Generated configuration | Prompt, match, selection and borders |
| SwayNC | Generated stylesheet | Notification cards and notification center |
| Hyprland | Managed Lua palette | Active window border |
| Kitty | Managed include file | Cursor, selection, ANSI accent slots, URL and active-tab accents |
| Portal-aware applications | XDG Desktop Portal Settings | Saved system accent |

Wallpaper rotation does not rerun these integrations. Applications that opt into the portal see the stable saved value. Applications that use their own drawing engines, ship a fixed brand palette, ignore the portal, or disable toolkit theming may continue using their own colors.

The project does not inject CSS into proprietary clients, patch installed binaries, or overwrite application-specific themes.
