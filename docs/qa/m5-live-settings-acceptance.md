# M5 Settings — live-apply acceptance

Run these checks after deploying the current branch from a logged-in Hyprland session. Record failures; do not treat a visible control or green unit-test result as proof of live behavior.

## Network
- Open Settings → Network and confirm NetworkManager state, device names/states, saved profiles and nearby Wi-Fi access points appear.
- Toggle Wi-Fi off and on. Confirm the switch tracks the real radio state and connectivity returns.
- Connect and disconnect one already-saved profile. Confirm the active device and connection update. Do not use a critical remote session for this test.
- Change a saved profile's name/SSID and IPv6 method. On Ethernet, toggle speed negotiation; with it disabled, choose a supported speed and duplex pair. Confirm NetworkManager read-back matches the values.
- Open All NetworkManager options and confirm the native editor exposes the remaining profile properties (DNS, routes, 802.1X, VPN and other fields). Do not enter or expose secrets in Settings.

## Appearance
- Change System → Light → Dark and back. Verify GTK/portal-aware apps follow the preference; restart apps that do not live-update.
- Confirm the active wallpaper remains the only chromatic accent source. Yellow, orange and brown remain excluded.

## Waybar
- Change panel position, thickness, font size, icon style, module placement and clock format one at a time. Confirm each change appears without an Apply button.
- Try Capsule, Minimal, Flat, Translucent, Islands, Outline and Compact. Confirm only neutral surface geometry/opacity changes; wallpaper-derived accents stay synchronized and module order/custom modules remain unchanged.
- Confirm every shipped Waybar module displays an icon only (no inline labels, counters or status text). Hover for details in tooltips. Click the Updates glyph and confirm Settings opens directly on Updates.
- Hide and restore one optional module, reorder modules, and load each layout preset.
- Use Restore defaults and confirm the previous default layout returns.
- Left-click the Waybar audio icon. Confirm the same popup contains a playback-output selector and microphone selector, each paired with a continuous 0–100% slider and mute switch. Select each available device and verify the corresponding default changes in WirePlumber; existing streams must not be moved automatically. Move a slider to an arbitrary value (for example 37%) and verify PipeWire reports the same value. Right-click must open the same popup, not a second selector; scroll still adjusts playback in five-percent steps.
- Click the audio icon repeatedly while the popup is open. Confirm exactly one audio-controls window/task entry remains and the existing popup is presented. Disconnect/reconnect an endpoint and use Refresh devices to confirm hotplug updates do not crash the popup.

## Image Viewer
- Open Image Viewer from the application menu and open a PNG, JPEG and WebP image. Confirm the footer reports the original pixel width and height, not the scaled display size.
- Open multiple images in one selection and navigate with Previous/Next. Confirm the filename, resolution and position update for each file.
- Launch Image Viewer repeatedly from the app menu and open image files from the file manager. Confirm one application window is reused and the selected files open in it.
- Attempt an unsupported or unreadable file. Confirm an error is displayed without crashing the viewer or affecting the desktop.

## Hyprland
- Change inner/outer gaps, layout, border width, corner radius, active/inactive opacity and each animation preset.
- Confirm changes take effect immediately. Check that opacity values persist after `hyprctl reload` and that no config errors appear.
- Restore defaults. Confirm a failed/invalid write leaves the last-known-good module in place.

## Displays and pointer

- Display discovery and settings transactions must run outside the GTK event thread. Settings must remain responsive while Hyprland is queried, reloaded or verified; affected controls are temporarily disabled to prevent overlapping writes. A failed operation must report its error after rollback rather than leaving the window unresponsive.

- Open **Settings → Hyprland → Displays**. Confirm every connected output is listed, including outputs that are connected but currently disabled. Disabled outputs must be clearly labelled.
- For each output, confirm the mode selector contains only modes reported by Hyprland. Confirm the scale selector updates when the mode changes and offers only scales that divide both pixel dimensions into whole logical dimensions.
- Apply a known-safe mode and scale to one output at a time. Verify the compositor reports the selected resolution, refresh rate and scale after reload.
- Allow the DRM/KMS mode switch to settle before evaluating read-back; a transient stale inventory must not trigger rollback. Monitor verification polls the compositor for up to eight seconds and reports the last observed state on timeout.
- On Hyprland start, confirm the automatic selector chooses the highest resolution advertised for each active output, then the highest refresh rate at that resolution. Confirm it uses runtime output names and never overrides an explicit saved Hyprland Studio display profile.
- Run `python ~/.local/lib/arch-hyprland-desktop/settings/current/scripts/settings/monitor_auto.py --dry-run` to inspect the selected best mode without changing the display. An unsupported or unverified live switch must restore the previously active mode.
- Test Automatic placement. On a multi-monitor setup, test Place to the right and Place to the left using a secondary display only. Confirm that the desktop remains reachable and that the displays do not become unintentionally overlapped or stranded. Do not change the primary display during the first test.
- Select a connected-but-disabled output only when ready to enable it. Confirm the editor reports success only after Hyprland reports the output enabled with the requested mode and scale. A disconnected or unverified output change must roll back and restore the previous settings.
- Change pointer sensitivity and Adaptive/Flat acceleration. Confirm cursor movement changes as expected and preferences survive a compositor reload.
- Test left-handed mouse buttons, natural scrolling, tap-to-click and disable-while-typing only on a device that supports the relevant input capability. Record unavailable hardware as not applicable rather than as a failure.
- Restore the previous display and pointer settings after acceptance. Do not alter the US International keyboard layout, existing keybindings or any disk/mount settings during this check.
## Keybindings
- Open Settings → Keybindings and search for a known shortcut and mouse gesture.
- Change one shortcut, press Enter and verify the new binding immediately works after Hyprland reload. Confirm duplicate/invalid bindings are rejected, a dated backup exists and a failed reload restores the original configuration. Restore the original shortcut after the check.

## Audio
- Change the default output and microphone; verify new streams use the selected defaults. Existing streams should not be moved automatically.
- On each physical card, switch Off and back On; verify the last active profile is restored.
- Confirm endpoint names match QPWGraph. No PipeWire restart should occur.

## Notifications
- Change radius, border width, padding, font size, spacing and opacity. Confirm the preview and SwayNC stylesheet update as you edit.
- Trigger a test notification from a terminal using `notify-send "Ouroboros test" "Live notification styling"`. Confirm popup styling and actions still work.

## Login Screen
- Confirm installer backup directories are not shown as duplicate theme choices.
- Confirm the Ouroboros Glass Qt Quick controls use explicit QQC2 and SDDM component namespaces and that the session chooser uses the SDDM model index API.
- Select Ouroboros Glass and confirm selection alone does not request administrator authorization or change SDDM. Preview it in test mode; this must not replace the active greeter.
- Change font, cursor theme and cursor size rapidly. Confirm the changes are coalesced into one Polkit request, the Settings window remains responsive during authorization, and only one privileged request can run at a time.
- Confirm a graphical Polkit password dialog appears when an SDDM operation is requested. If it does not, verify the authentication agent process is running in the Hyprland session.
- Click Activate selected theme and authorize the change. Click Use current desktop wallpaper for the login screen. Confirm the Polkit helper copies it to /var/lib/sddm/ouroboros and the selected theme uses that image with translucent username/password fields.
- Do not restart SDDM during an active session. At the next planned reboot, verify the image loads before user login, even when the original wallpaper volume is not mounted.
- Confirm autologin, account authentication and session selection are unchanged.

## Updates
- Run Check for updates. Confirm project, Arch and Flathub results are shown separately.
- Confirm the check does not refresh Pacman databases, install packages, reboot or change services.

## Zsh
- Open a new Kitty window or terminal after the deployment (or log out/in once).
- Run `printf '%s\n' "$SHELL"` and confirm the account shell is Zsh; run `echo "$ZSH_VERSION"` and confirm a version is printed.
- Confirm history, completion, prompt, arrow-key history search, and aliases `ll`, `la`, `..` work.
- Confirm existing lines outside the Ouroboros managed `~/.zshrc` block remain intact, a dated backup exists, and the current file is mode 0600.

## Regression boundaries
- Verify no Plasma/KDE desktop session or KDE System Settings package was installed.
- Verify the machine's existing disks and mounts are unchanged and `/mnt/storage` remains untouched.
- Verify the project still deploys with the single user-level deployment command. SDDM changes are delayed until greeter start; the other supported settings should be immediate.

## Final owner-operated Settings acceptance — 2026-12-03

The owner completed the live desktop acceptance checks and confirmed the following functions work correctly:

- Appearance: Light/Dark switching applies immediately.
- Waybar: all seven surface themes work; module visibility, placement and ordering controls work.
- Hyprland Studio: gaps, borders, corner radius and opacity changes work and persist after reload.
- Keybindings: editing shortcuts works and the resulting bindings activate correctly.
- Audio: per-device volume, mute and default-output controls work; physical-device profile Off/restore works.
- Notifications: selected styling and behavior apply correctly.
- Network: Wi-Fi controls, including connection and disconnection, work.
- Login Screen: SDDM theme preview and application work at the next greeter start.
- Updates: read-only update checks correctly report updates without applying them.
- Input: US International dead-key layout and special-character input work.
- Backup/recovery: backup creation and restoration of a test configuration work.

**M5 owner-operated live acceptance: PASS for the functions listed above.** This records the owner's physical-desktop confirmation and does not expand the documented scope of backup/recovery into whole-system, package, service or boot rollback.
