# M5/M6 Interactive Desktop Acceptance — Ouroboros Beta 1.0.0-beta.1

## Purpose and evidence boundary

This runbook covers the acceptance checks that require the owner's logged-in Hyprland session. GitHub Actions runs as a restricted service account and cannot inspect or control the interactive Wayland session. A green Physical CI result therefore does not replace these checks.

Run the application checks as the normal desktop user from the application menu. Do not use `sudo`, run installer apply commands, change packages, restart the session, or reboot for this acceptance. The protected `/mnt/storage` path remains out of scope.

## 1. Settings

1. Open **Settings** from the application menu.
2. Confirm the six sections are present: Appearance, Waybar, Hyprland, Audio, Notifications and Updates.
3. Open **Waybar** and locate **Surface style**.
4. Select each style and use **Preview**: Capsule, Minimal, Flat and Translucent.
5. Confirm the preview changes only neutral surface, border, opacity and corner treatment. Chromatic accents must still come only from the currently active wallpaper.
6. The existing Capsule style is the default. Previewing does not change the running panel. Apply a different style only if you want to keep it; **Restore defaults** restores the project defaults.

Record whether Settings opens, whether all six pages render, and whether each preview is readable in the current light/dark mode. A launch failure should be recorded without repeatedly relaunching the app; the private startup diagnostic is at the user state path documented in the Settings implementation.

## 1A. Audio endpoint names and hardware profiles

1. Open **Settings → Audio**.
2. Confirm the playback and microphone selectors use the same human-readable endpoint labels shown in QPWGraph. These are read from PipeWire node descriptions; saved friendly aliases do not override them.
3. Under **Audio hardware**, confirm physical cards are grouped separately from their playback/capture endpoints. Each card shows its current profile, an Enable/Disable switch and the profiles WirePlumber reports.
4. Select **Off** using the switch for a device that is not currently the default output or microphone. Confirm its associated endpoints disappear from the playback and input selectors, then enable it again and confirm the previously active profile returns.
5. While a card is enabled, choose another profile that WirePlumber marks available and confirm the endpoint list refreshes. Profiles marked **Availability unknown** are explicitly labelled; do not use them as routine acceptance targets unless you intend to test that hardware mode.
6. Do not disable the only active/default output or microphone during this check. Changing a hardware profile can interrupt streams and may remove its endpoints. Use an alternative device first.

The owner-provided PipeWire/QPWGraph inventory on 2026-12-02 included these endpoint labels:

- Navi 21/23 HDMI/DP Audio Controller Digital Stereo (HDMI 3) [Q27G2SG4]
- H510-PRO Wireless headset Analog Stereo
- H510-PRO Wireless headset Mono
- PCM2902 Audio Codec Analog Stereo

The H510-Pro and PCM2902 cards expose both playback and capture endpoints. Hardware devices that are already Off have no active endpoint label in QPWGraph; Settings falls back to the PipeWire hardware description until a profile creates endpoints.

**Owner live acceptance: pending.** The owner has provided the device and profile inventory. The new Settings screen must still be deployed and the QPWGraph-name, Off/restore and alternate-profile behavior checked in the live desktop before this feature is accepted.

## 2. Hyprshot

Use the tracked keybindings:

| Shortcut | Expected capture |
|---|---|
| `Print` (Print Screen) | Active monitor |
| `Super + Print` (Print Screen) | Active window |
| `Super + Shift + Print` (Print Screen) | Interactive region selection |

For each shortcut, confirm that a screenshot is saved in the Pictures directory and copied to the clipboard. Check the resulting image before sharing it; close or hide private windows, notifications and account details first. Hyprshot uses Grim internally as a capture dependency; no separate Grim workflow is required.

### Owner-operated shortcut activation — 2026-12-02

The owner deployed the corrected Hyprland Lua configuration and reloaded the compositor. The reload returned `ok`, and `hyprctl configerrors` reported no configuration errors. The owner confirmed that `Print`, `Super + Print`, and `Super + Shift + Print` all activate successfully; `Super + Q` also works, confirming that general desktop bindings are available again. This closes the live shortcut-activation check. The owner additionally confirmed on 2026-12-02 that all three capture modes save screenshots in Pictures and copy them to the clipboard. This closes the complete Hyprshot monitor/window/region acceptance check.

### Owner-operated Steam game launch — 2026-12-02

The owner confirmed that an already-installed game launches and works from Steam. Combined with the successful RX 6750 XT RADV Vulkan summary, this closes the Steam runtime/game-launch acceptance check. The game title and personal library details are intentionally not recorded.

## Window management with mouse

The shipped profile now provides the Hyprland 0.55 Lua mouse gestures:

| Gesture | Expected behavior |
|---|---|
| Hold **Super** + drag with **left mouse button** | Move the window within the current workspace |
| Hold **Super** + drag with **right mouse button** | Resize the active window |

The drag threshold is 10 pixels. Verify with a tiled application window and a floating application window. For the reported issue, the decisive check is to move a tiled window to a different position in the same workspace without sending it to another workspace. Confirm the active workspace does not change. If movement fails, record whether the problem affects tiled windows, floating windows, or both, and do not alter layout or compositor settings.

**Owner live acceptance: PASS — 2026-12-02.** The first live check exposed that the workstation's local checkout was 67 commits behind the same-named GitHub branch, so the deployed Lua file lacked both mouse declarations. After a clean fast-forward to the branch head and deployment, `hyprctl reload` returned `ok`, `hyprctl configerrors` was empty, and `hyprctl binds -j` showed both mouse bindings registered with `mouse: true`: `mouse:272` → `drag` and `mouse:273` → `resize`. The owner then confirmed that moving and resizing windows work consistently. This closes live mouse window-management acceptance.

## 3. Wallpapers and live palette synchronization

1. Open **Wallpapers** from the application menu.
2. Expand **Live-session acceptance** and choose **Run live checks**. This is a read-only readiness check; it does not change the wallpaper, start/reload services, capture the screen or modify preferences.
3. Confirm the report identifies the selected folder, the current image, a successful image decode, a matching saved/extracted palette, and the configured XDG Desktop Portal, GTK, Qt, Fuzzel, SwayNC, Hyprland, Waybar and Kitty consumers.
4. Choose **Next** once. Confirm the wallpaper changes and that the newly extracted palette updates the desktop accents. Use an image with a clearly different eligible hue so the change is observable.
5. Check the visible GTK/Settings, Qt, Fuzzel, SwayNC, Hyprland window-border, Waybar and Kitty terminal accents. They should use the same wallpaper-derived accent while retaining the selected Light/Dark mode.

   Before querying the value, confirm the dedicated backend service is active:

   ```bash
   systemctl --user is-active arch-hyprland-accent-portal.service
   ```

   The expected result is `active`. The service is enabled in the user session and is supervised by systemd; D-Bus activation is retained as a fallback.
   Query the standardized portal value from the user session with:

   ```bash
   gdbus call --session --dest org.freedesktop.portal.Desktop --object-path /org/freedesktop/portal/desktop --method org.freedesktop.portal.Settings.Read org.freedesktop.appearance accent-color
   ```

   The returned three sRGB components should match the active wallpaper accent after conversion to the 0–1 range.
6. Confirm no yellow, orange or brown accent is published. When an image has no eligible accent, an explicitly marked grayscale fallback derived from that same image is expected; a fixed blue/purple fallback is not.
7. Note the selected global Light/Dark mode. Change the wallpaper once more and confirm that the mode does not change.

Do not accept the active image's color as a permanent theme or preset. Each wallpaper must supply its own eligible accent, or its own image-derived neutral fallback.

## Owner-operated live readiness result — 2026-12-01

The owner ran **Wallpapers → Live-session acceptance → Run live checks** after deploying Alpha.110.5. The result was:

```text
READY — live interfaces and saved wallpaper palette are consistent.
Session: ready_for_manual_visual_acceptance
Wallpaper state: ready
Image files: 26
Current image decoded: yes
Palette matches current image: yes
Accent hues allowed: yes
Waybar: OK
GTK 3: OK
GTK 4: OK
Fuzzel: OK
SwayNC: OK
Hyprland: OK
Kitty: OK
Qt 5: OK
Qt 6: OK
XDG Desktop Portal: OK
```

This closes the live configuration/readiness check for the currently selected wallpaper and confirms the Waybar checker correction. It establishes that the saved palette matches the decodable active image, the selected accent passes the hue policy, and all listed consumer configurations/interfaces report ready.

This readiness report alone is not visual acceptance. The owner-operated visible second-wallpaper transition and automatic timed-rotation checks are recorded below and close the corresponding M6 acceptance gates.

## Owner-operated second-wallpaper transition — 2026-12-01

After the live readiness checks passed, the owner selected **Next** in Wallpapers and confirmed that the new wallpaper's derived accent propagated visibly across Waybar, GTK, Fuzzel, SwayNC, Hyprland and Kitty. The selected Light/Dark appearance mode remained unchanged.

This closes the manual second-wallpaper accent-transition check for the observed session. The owner has also subsequently confirmed that automatic timed rotation updates wallpaper-derived accents together with the rotating images; that separate timed-rotation result is recorded below.

## 4. Timed rotation

<badge>Owner-confirmed — passed 2026-12-01</badge>

The owner confirmed that automatic wallpaper rotation is functioning and that wallpaper-derived accents update in sync with the rotating images. This closes the timed-rotation and palette-transition acceptance check based on the owner's live confirmation.

The exact configured interval and number of observed cycles were not specified. The documented normal target remains **15 minutes**, but this record does not independently attest to the interval value.

The pause-on-unavailable-folder behavior remains a documented safety requirement, not part of the reported timed-rotation observation.

## 5. Record the result

Record only the following non-sensitive evidence:

- Date and whether Settings launched and its six sections rendered.
- Preview result for Capsule, Minimal, Flat and Translucent.
- Hyprshot result for monitor, window and region capture, including save and clipboard behavior.
- Wallpapers live-check result and whether Next changed both image and palette.
- Whether GTK, Qt, Fuzzel, SwayNC, Hyprland Waybar, Kitty and the XDG Desktop Portal reported or displayed a consistent palette.
- Whether Light/Dark stayed selected through wallpaper changes.
- Whether automatic timed rotation kept wallpaper and derived accents synchronized; record the configured interval only when directly observed.

Do not include passwords, account identifiers, QR codes, private library paths, storage UUIDs or screenshots containing personal information. A failed check remains open; do not mark a milestone complete based only on package presence or CI.
