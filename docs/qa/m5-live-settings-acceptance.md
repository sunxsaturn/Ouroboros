# M5 Settings — live-apply acceptance

Run these checks after deploying the current branch from a logged-in Hyprland session. Record failures; do not treat a visible control or green unit-test result as proof of live behavior.

## Network
- Open Settings → Network and confirm NetworkManager state, device names/states, saved profiles and nearby Wi-Fi access points appear.
- Toggle Wi-Fi off and on. Confirm the switch tracks the real radio state and connectivity returns.
- Connect and disconnect one already-saved profile. Confirm the active device and connection update. Do not use a critical remote session for this test.
- Confirm secured networks do not display passwords and Settings does not request or store Wi-Fi secrets. New/advanced profiles remain inside NetworkManager's own secure editor.

## Appearance
- Change System → Light → Dark and back. Verify GTK/portal-aware apps follow the preference; restart apps that do not live-update.
- Confirm the active wallpaper remains the only chromatic accent source. Yellow, orange and brown remain excluded.

## Waybar
- Change panel position, thickness, font size, icon style, module placement and clock format one at a time. Confirm each change appears without an Apply button.
- Try Capsule, Minimal, Flat, Translucent, Islands, Outline and Compact. Confirm only neutral surface geometry/opacity changes; wallpaper-derived accents stay synchronized and module order/custom modules remain unchanged.
- Hide and restore one optional module, reorder modules, and load each layout preset.
- Use Restore defaults and confirm the previous default layout returns.
- Left-click the Waybar audio icon. Choose a playback device and microphone independently, set each level in five-percent steps, and toggle mute. Right-click to switch the default device; scroll over the icon to adjust default playback volume by five percent.

## Hyprland
- Change inner/outer gaps, layout, border width, corner radius, active/inactive opacity and each animation preset.
- Confirm changes take effect immediately. Check that opacity values persist after `hyprctl reload` and that no config errors appear.
- Restore defaults. Confirm a failed/invalid write leaves the last-known-good module in place.

## Keybindings
- Open Settings → Keybindings and search for a known shortcut and mouse gesture.
- Confirm the list filters by key, action and category and clearly states that rebinding is not yet available.

## Audio
- Change the default output and microphone; verify new streams use the selected defaults. Existing streams should not be moved automatically.
- On each physical card, switch Off and back On; verify the last active profile is restored.
- Confirm endpoint names match QPWGraph. No PipeWire restart should occur.

## Notifications
- Change radius, border width, padding, font size, spacing and opacity. Confirm the preview and SwayNC stylesheet update as you edit.
- Trigger a test notification from a terminal using `notify-send "Ouroboros test" "Live notification styling"`. Confirm popup styling and actions still work.

## Login Screen
- Preview an installed SDDM theme in test mode. This must not replace the active greeter.
- Change one theme/font/cursor setting. Confirm Polkit authorization appears and the change is saved for the next greeter start only.
- Do not restart SDDM during an active session. At the next planned logout/reboot, verify the greeter appearance.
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
