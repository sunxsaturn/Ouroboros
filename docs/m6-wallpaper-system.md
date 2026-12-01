# M6 — Local Wallpaper App, Rotation and Dynamic Desktop Palette

**Status:** Planned. No wallpaper application or rotation service is claimed as implemented by this milestone yet.

## Product direction

M6 adds one dedicated **Wallpaper** application. It works only with images the user already has and chooses manually.

There is deliberately no online search, discovery engine, wallpaper scraper, automatic downloader, curated remote feed or AI-generated collection. The user selects a local folder; the application rotates images found inside that folder.

The Wallpaper application is separate from the central Settings app:

- **Wallpaper** owns folder selection, rotation, current image, interval and palette behavior.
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
- If a selected volume is unmounted or the folder disappears, pause safely and explain the problem; do not silently select a different folder.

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
- Prefer eligible blue, purple, red, black, white and green hues.
- If dominant wallpaper colors are prohibited, choose another eligible color from the same image or derive a safe nearby hue.
- Avoid low-contrast text and focus indicators.
- Keep a safe default palette when the image cannot be decoded or no suitable color is available.
- Provide a manual accent override in Settings as a future-compatible option; it must not block automatic updates when set to wallpaper-driven mode.

## Settings and service architecture

- Store wallpaper preferences in the user's XDG config/state directories.
- Use a bounded user-level systemd timer/service or equivalent event-driven scheduler.
- No root privileges, privileged daemon, system-wide timer or AUR package.
- Rotation service reads only the explicitly configured folder list.
- Validate paths and reject symlinks or any path resolving inside /mnt/storage.
- Use a last-known-good wallpaper and palette when a rotation fails.
- A crash, logout or missing mount must not cause a busy loop or repeated notifications.

## Acceptance checklist

- [ ] Folder picker selects an existing directory and reports its image count.
- [ ] Only explicitly selected folders are scanned.
- [ ] Protected /mnt/storage paths are rejected without traversal.
- [ ] Interval presets and custom interval persist across login/reboot.
- [ ] Pause/resume, next/previous and random/sequential modes work.
- [ ] Random mode avoids immediately repeating the same image when possible.
- [ ] Wallpaper changes work on the physical Wayland session.
- [ ] Folder unmount/missing file/decode failure is handled safely.
- [ ] Palette extraction is deterministic and independently tested.
- [ ] Prohibited accent hues are excluded/fallback logic works.
- [ ] GTK, Qt, Waybar, Fuzzel, SwayNC and Hyprland consumers update from shared tokens where supported.
- [ ] Light/Dark mode stays selected when the wallpaper changes.
- [ ] Wallpaper images are never downloaded or modified by the app.

## Explicitly out of scope

- Internet wallpaper search or discovery.
- Automatic acquisition, scraping or downloads.
- AI wallpaper generation.
- A remote wallpaper catalog that the user must curate.
- Accessing or managing the protected /mnt/storage path.
