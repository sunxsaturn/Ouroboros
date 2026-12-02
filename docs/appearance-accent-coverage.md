# Wallpaper accent coverage

## One source of truth

The active local wallpaper remains the only source of chromatic accent color. The wallpaper engine extracts an eligible accent and secondary color, rejects yellow, orange and brown, and uses a grayscale fallback derived from that same image when no eligible hue is available. Changing wallpapers does not change the selected System/Light/Dark preference.

The desktop publishes that palette through two paths:

1. The standard XDG Desktop Portal Settings interface exposes `org.freedesktop.appearance/accent-color` as three sRGB floating-point components in the range 0–1. Compatible sandboxed and host applications can query it and receive `SettingChanged` when the wallpaper changes.
2. Direct integrations update the applications and desktop components that use their own configuration formats.

The portal value is read-only to clients. An application has to opt in to reading it; publishing the setting cannot force an application to change its interface.

## Direct integrations

| Component | Integration | Expected behavior |
|---|---|---|
| GTK 3 and GTK 4 | Managed accent CSS | Buttons, focus, selection and progress accents |
| Qt 5 and Qt 6 | qt5ct/qt6ct generated palettes | Highlight and accent roles where the app/style uses them |
| Waybar | Generated stylesheet | Workspace, audio, focus and module accents |
| Fuzzel | Generated configuration | Prompt, match, selection and border accents |
| SwayNC | Generated stylesheet | Notification cards and notification-center accents |
| Hyprland | Managed Lua palette | Active window border |
| Kitty | Managed include file | Cursor, selection, ANSI accent slots, URL and active-tab accents |
| Portal-aware applications | XDG Desktop Portal Settings | System accent for apps that consume the standard setting |

The managed Kitty file changes accent-specific keys only. The user's background, foreground, font, keybindings and other Kitty options remain user-owned. Existing GTK CSS outside the generated block is also retained.

## What cannot be forced

System accent support is an application choice, not a global compositor override. Apps that use their own drawing engine, ship a fixed brand palette, ignore the desktop portal, or disable toolkit theming may keep their own colors. This can include parts of Electron/Chromium applications, Steam, Spotify, games and REAPER. Native file dialogs or isolated GTK/Qt widgets inside such apps may still follow system settings even when the main window does not.

The project does not inject CSS into proprietary clients, patch installed application binaries, modify sandbox permissions, or overwrite app-specific themes to simulate universal support. Use each application's own appearance controls where available. The live acceptance report checks the project's direct consumers and the active portal value separately.
