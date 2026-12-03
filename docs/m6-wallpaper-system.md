# M6 — Wallpapers, Rotation and Dynamic Desktop Palette

**Status — Ouroboros Beta 1.0.0-beta.1: PASS (owner-confirmed 2026-12-01).** The live readiness report confirmed 26 image files, successful current-image decoding, palette consistency and all listed consumer interfaces ready. The owner then confirmed visible accent propagation after a second wallpaper change across Waybar, GTK, Fuzzel, SwayNC, Hyprland and Kitty without changing Light/Dark mode, and confirmed automatic timed rotation keeps wallpaper-derived accents synchronized. The exact configured interval and number of observed cycles were not recorded; the documented normal target remains 15 minutes. Qt 5/6 and XDG Desktop Portal readiness was reported at the interface/configuration level, not as separate visual acceptance.

## Product direction

M6 adds one dedicated **Wallpapers** application. It works only with images the user already has and chooses manually.

There is deliberately no online search, discovery engine, wallpaper scraper, automatic downloader, curated remote feed or AI-generated collection. The user selects a local folder; the application rotates images found inside that folder.

The Wallpapers application is separate from the central Settings app:

- **Wallpapers** owns folder selection, rotation, current image, interval and palette behavior.
- **Settings** owns desktop-wide preferences and may show the selected wallpaper source or link to Wallpaper.
- The wallpaper service is a user-level service/timer and runs only for the logged-in desktop user.

## Required application behavior

### Folder selection

- Provide a graphical folder picker.
- Store one explicitly selected local folder at a time; the user can change that folder whenever they like.
- Show the selected path, image count, availability and current image.
- Support add/remove folder and rescan actions.
- Recognize common image formats (PNG, JPEG, WebP, AVIF where the chosen decoder supports it).
- Do not copy, move, rename or modify the wallpaper files.
- Do not crawl the home directory or unrelated disks.
- Never access the protected /mnt/storage path, even if a directory picker is used. The user's ordinary wallpaper folder on another explicitly selected volume remains available.
- If a selected volume is unmounted or the folder disappears, persistently pause rotation, clear the due time, stop the user timer on its next tick and explain the problem; do not silently resume when the volume returns.

### Rotation

- Configurable interval, including practical presets (for example 5, 10, 15, 30 minutes, 1 hour) and a custom value.
- Start, pause and resume controls.
- Next and previous wallpaper actions.
- Sequential or random order, with no immediate repeat when more than one image is available.
- Display the current image, source folder and next-change time.
- Persist settings across login and reboot.
- Do not rotate while paused or when the chosen source folder is unavailable.
- Apply images using the installed Wayland wallpaper backend (initial target: awww).
- No service restart of audio, Waybar or Hyprland just to change a wallpaper.

### Boot and session restoration

The Wallpaper state records the exact current image independently of the timed-rotation state. A dedicated user-level oneshot service is wanted by `graphical-session.target`, ordered after the awww daemon, and runs the Wallpaper engine's bounded `--restore` operation. It waits briefly for the daemon's query interface, then reapplies the saved image without advancing the playlist, changing the active/paused choice or resetting `next_change`. The existing 15-second rotation timer remains responsible only for changes that are actually due. The restore service is user-scoped and does not require root.

### Wallpaper-driven color system

Every wallpaper change triggers a deterministic local palette extraction step:

1. Decode and downsample the selected image.
2. Extract dominant and secondary candidate colors.
3. Check hue/saturation/value and contrast suitability.
4. Generate shared semantic tokens (accent, secondary accent, surface tint, border, focus and related derived values).
5. Keep readable foreground/background contrast for the active System/Light/Dark scheme.
6. Publish the resulting tokens to project-owned components.

Target consumers:

- GTK project-owned applications and supported GTK apps.
- Qt palette integration where supported.
- Waybar themes, icons and indicators.
- Fuzzel menus.
- SwayNC notification center and popup styles.
- Hyprland active/inactive borders and supported decorations.
- Other project-owned shell components.

Wallpaper colors control accents and coordinated styling; the global System/Light/Dark selection still controls light/dark surfaces and foreground behavior. A wallpaper change must not unexpectedly switch the user's selected light/dark mode.

### Palette safeguards

- Yellow, orange and brown remain prohibited project accent colors.
- Use eligible hues present in the selected wallpaper itself; do not inject a predefined accent palette.
- If dominant wallpaper colors are prohibited, choose another eligible color from the same image or derive a safe nearby hue.
- Avoid low-contrast text and focus indicators.
- If no eligible chromatic accent exists, derive a neutral grayscale fallback from that same image's average luminance. Do not substitute a fixed blue/purple accent. Keep neutral black/white surfaces and readable foregrounds when no image palette is available.
- Do not provide a manual accent override or persist a screenshot's accent as a theme choice. The active wallpaper is always the sole source of chromatic accent tokens.

## Settings and service architecture

- Store wallpaper preferences in the user's XDG config/state directories.
- Use a bounded user-level systemd timer/service or equivalent event-driven scheduler.
- No root privileges, privileged daemon, system-wide timer or AUR package.
- Rotation service reads only the explicitly configured folder list.
- Validate paths and reject symlinks or any path resolving inside /mnt/storage.
- Use a last-known-good wallpaper and palette when a rotation fails. If wallpaper or palette publication fails, restore the previous wallpaper, semantic palette tokens and rotation state; report any rollback failure explicitly.
- A crash, logout or missing mount must not cause a busy loop or repeated notifications.

## Alpha.87 — local folder rotation and safe palette foundation

The GTK4 Wallpapers application is deployed from the same installer bundle as Settings, but has its own desktop entry and owns only wallpaper behavior.

- Select one existing local folder with a native folder picker. The scanner inspects only direct children; it never crawls home or unrelated disks.
- Support PNG, JPEG, WebP, AVIF and GIF extensions when decoders are installed. Symlink files are skipped; decode failures are reported and another candidate is tried.
- Choose 5, 10, 15, 30 or 60-minute presets, or a custom interval from 5 minutes to 24 hours.
- Choose sequential or random order. Random mode avoids immediately repeating the current image when more than one image exists.
- Start/pause rotation; apply Next and Previous manually; show the current image, selected folder and image count.
- A user-level systemd timer checks the persisted due time every 15 seconds (1-second timer accuracy). The one-shot service rotates only when active and when the selected interval has elapsed, so the schedule is not reset by the polling frequency. A due change is applied within at most one timer polling interval under a healthy user session. The awww daemon is a separate user service started when a wallpaper is applied.
- The engine uses the installed awww CLI with a bounded fade transition and crop scaling. It does not restart Waybar, Hyprland or audio services.
- Palette extraction uses GdkPixbuf downsampling and deterministic RGB/HSV ranking. Yellow, orange and brown hues are rejected; when no eligible accent exists, a neutral grayscale pair is derived from the selected image's average luminance rather than injecting a fixed chromatic fallback.
- Every scheduled or manual wallpaper change extracts a new palette from the incoming image and applies it to GTK3/GTK4 accent CSS, Qt 5/6 selection/link roles, Fuzzel prompt/selection/border colors, SwayNC CSS, Hyprland active/inactive window borders and Waybar.
- User-owned GTK/SwayNC CSS outside a clearly marked generated block is preserved. All managed files use symlink/path guards, content hashes and rollback snapshots.
- SwayNC reloads CSS when running; Hyprland reloads its generated palette module when a compositor session is available. GTK applications read their CSS at startup; Qt applications may need restarting; Fuzzel reads the updated file on next launch.
- The timer path is integration-tested to verify the next image, its new accent and the shared project appearance bridge are updated together; subsequent Settings/Waybar Apply operations preserve wallpaper-driven accents.
- Images are never copied, renamed, modified or downloaded. An unavailable folder is paused safely; no alternate folder is selected. The protected `/mnt/storage` path is rejected before scanning.

This is the M6 foundation, not complete palette synchronization. GTK/Qt/Fuzzel/SwayNC/Hyprland consumers, visual accessibility and live rotation acceptance on the physical Wayland session remain open.

## Alpha.102 — in-app live-session acceptance

Wallpaper now includes a collapsed **Live-session acceptance** section with a **Run live checks** action. It runs as the normal desktop user, unlike the isolated self-hosted CI account.

- The same shared session module is used by the CI command and Wallpapers app; there is no duplicate probe implementation.
- It verifies the user-owned runtime directory, Wayland and Hyprland control sockets, active monitor query, required command availability and user-systemd unit states.
- A separate read-only state inspection validates the selected folder, direct-child image count, current image path, successful image decode, stored palette source and freshly extracted accent pair.
- It checks that GTK3/GTK4, Qt 5/6 (when installed), Fuzzel, SwayNC, Hyprland and Waybar managed files contain the current wallpaper accent.
- It does not change wallpapers, import session variables, start/reload/stop units, capture screenshots or modify configuration/preferences.
- A passing report is only readiness; the user still visually confirms a manual Next transition and one timed change (5-minute interval recommended for acceptance).

Physical CI deliberately remains isolated and is expected to report that it cannot see the interactive desktop. The app-level action provides the real-session check without weakening runner permissions.

## Alpha.103 — usable previews and folder activation

- The application uses a scrollable window so the preview gallery, interval fields and rotation actions remain reachable on smaller displays.
- The selected folder displays image thumbnails in pages of 24. Selecting a thumbnail applies that image and synchronizes its wallpaper-derived accent palette.
- Selecting a folder immediately attempts to apply its first usable image and displays the result or a concrete backend error. The folder and preview gallery remain available if applying the image fails.
- Automatic rotation remains an explicit user action: set a preset/custom interval and order, then choose Start automatic rotation. The UI states whether rotation is active and when the next change is due.
- Rotation does not silently start merely because a folder was selected; this avoids unexpected timed changes after a user changes the source folder.

## Acceptance checklist

- [x] Folder picker selects an existing directory and reports its image count.
- [x] Only direct image files inside the explicitly selected folder are scanned.
- [x] Protected /mnt/storage paths are rejected before traversal.
- [x] Interval presets and custom interval persist in user-local preferences.
- [x] Pause/resume, next/previous and random/sequential modes are implemented.
- [x] Random mode avoids immediately repeating the same image when possible.
- [ ] Early graphical-session restoration is deployed and visually confirmed after a cold boot, including the wallpaper-derived accents.
- [ ] Wallpaper changes work on the physical Wayland session.
- [x] Palette/state publication failures attempt to restore the previous wallpaper and palette; rollback errors are surfaced.
- [x] Missing/unmounted folders persistently pause rotation without silently resuming; missing image files are skipped during candidate selection.
- [x] Palette extraction is deterministic and independently tested.
- [x] Prohibited accent hues are excluded; neutral fallback is derived from the same image rather than a predefined chromatic palette.
- [x] GTK, Qt, Waybar, Fuzzel, SwayNC and Hyprland palette consumers have generated wallpaper-token integrations.
- [ ] Physical live-session reload and cross-application visual acceptance is complete; owner visual approval currently covers only the active wallpaper and Waybar pairing.
- [x] The read-only Physical CI probe distinguishes an isolated/headless runner from a live graphical session without modifying desktop state.
- [x] The Wallpapers app exposes the same read-only live-session check and verifies current image decoding, palette/image consistency and managed consumer files.
- [ ] Live checks are run from the user's interactive Hyprland session and the visual transition is manually accepted, including a second wallpaper with a visibly different eligible hue.
- [x] Physical CI reports whether a live Wayland/Hyprland session is available without changing desktop state.
- [ ] Light/Dark mode stays selected when the wallpaper changes.
- [x] Wallpaper images are never downloaded or modified by the app.

## Explicitly out of scope

- Internet wallpaper search or discovery.
- Automatic acquisition, scraping or downloads.
- AI wallpaper generation.
- A remote wallpaper catalog that the user must curate.
- Accessing or managing the protected /mnt/storage path.


### Alpha.108.2 — neutral fallback validation

- The shared appearance bridge preserves the wallpaper engine's image-derived grayscale values when \`fallback_used\` is true.
- Read-only live-session checks accept grayscale accents only when the same explicit fallback flag is present; arbitrary neutral or low-saturation accent tokens are not accepted as normal chromatic wallpaper accents.
- The complete acceptance test verifies that all configured consumers use the same neutral fallback and that the check remains read-only.
