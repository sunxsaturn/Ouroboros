# Ouroboros changelog

This file is a concise index, not a replacement for the version-specific release records.

## 1.4.1 — visual synchronization and reliability hardening

- Synchronize the canonical SDDM PNG background, master crest, validated accent and 30px XCursor payload on every wallpaper palette publication.
- Refresh the live Hyprland cursor manager through a verified user-owned socket, including when the systemd user environment contains an obsolete compositor signature.
- Add five selectable pointer designs and guarantee that idle and clickable roles share identical rendered artwork.
- Use original wallpaper-recolored Ouroboros Arcana SVGs for every Waybar module glyph across all surface styles.
- Sandbox the Waybar, awww and wallpaper user services and audit the service controls, pinned Actions, least-privilege permissions and persistent-runner trust boundary.

## Unreleased — Ouroboros Arcana visual identity

- Lock the workstation to one Obsidian Dark appearance across Settings, Waybar, Wallpaper Studio, Control Center, GTK, Qt and Fuzzel; remove Light/System selectors and ship no light Waybar, Qt or Fuzzel theme assets.
- Make the installer publish one Waybar stylesheet, migrate legacy preferences to Dark, back up and remove obsolete per-user style-light.css/style-dark.css files, and validate the 64px panel geometry.
- Increase Waybar Arcana artwork to 56px, workspace artwork to 52px, system-tray icons to 52px and the panel floor to 64px while preserving module order and custom CSS.
- Improve wallpaper accent extraction with higher-resolution sampling and area/chroma-weighted allowed hue families; derive a secondary accent only when it is materially present and use image-derived silver for neutral or prohibited-only images.
- Keep cursor source artwork colors immutable during wallpaper rotation; cursor artwork no longer inherits the dynamic wallpaper accent.
- Keep Obsidian Dark GTK base and compatibility stylesheets identical, and retain dark high-contrast accessibility support without a Light mode.
- Remove the obsolete Light-theme tests and documentation paths; add dark-only migration and palette regressions.

- Keep Arcana Waybar artwork present even when a wallpaper hue is excluded; use neutral silver for yellow/orange/brown palettes and retain contrast-safe accent styling.
- Reinstall the Arcana icon layer during live wallpaper updates while preserving custom Waybar CSS before and after the managed palette block; refuse malformed or ambiguous block markers without replacing the stylesheet.
- Enlarge Waybar Arcana module artwork to 48px, workspace symbols to 42px and tray icons to 40px; enforce a 56px minimum panel thickness and migrate older saved layouts without discarding module placement.
- Refresh icon-theme caches after deploy and palette recoloring; remove only a stale, regular cache when cache generation is unavailable so stale lookup data cannot mask new SVG files.
- Standardize on one Ouroboros-Cursor theme with a Royal Broadsword pointer for both idle and clickable roles; migrate old pointer preferences, propagate cursor variables into systemd/D-Bus activation and refresh Hyprland's live cursor manager at session start.
- Check Flatpak applications and runtimes in both per-user and system installations; download system refs through Polkit, retain stdout and stderr in failure reports, and keep every Flatpak operation download-only.
- Install pacman-contrib and its fakeroot requirement in the base manifest; run privileged checkupdates downloads with a root-created temporary database under /run rather than the predictable /tmp/checkup-db-0 path.
- Set wallpaper rotation to a one-minute default, allow one-minute custom intervals, and migrate the old schema-1 15-minute default without overwriting deliberately chosen custom intervals.
- Accept the installer-managed desktop-user ACL on the root-owned SDDM wallpaper snapshot while continuing to reject world-writable directories; cover both permissions in wallpaper-engine tests.
- Keep wallpaper-derived Arcana SVG accents legible against dark and light surfaces by enforcing a 3:1 non-text contrast floor while preserving silver and black artwork.
- Add explicit Arch and Flatpak download-only actions to Settings, plus an opt-in automatic-download-after-manual-check preference; use checkupdates --download and Flatpak --no-deploy without installing or deploying software.

- Increase the recolorable Waybar Arcana SVG glyphs from 22px to 28px, workspace marks from 18px to 24px and native system-tray icons to 24px, with tighter local spacing so larger icons remain legible without inflating the panel; preserve explicit user tray-size overrides.

- Keep user-modified Waybar stylesheets intact without allowing a Waybar ownership conflict to abort or roll back GTK, Qt, Fuzzel and the remaining global appearance update; surface the Waybar-only skip explicitly.

- Safely migrate earlier Adwaita-era GTK appearance state when the only post-write difference is the exact Arcana icon/cursor preference update; reject unrelated or user-edited GTK settings instead of adopting their hashes blindly.
- Ship and activate a complete first-party Obsidian GTK 3/4 widget theme instead of selecting Adwaita; install light/dark assets in modern and legacy theme roots with transactional replacement, dated backups and symlink refusal.
- Make Settings refresh reapply the saved GTK theme and Waybar Studio render while retaining neutral widget surfaces and per-user layout preferences.
- Expose only the dedicated Obsidian GTK theme directory read-only to Flatpak; reconcile GTK icon/cursor settings writes without invalidating appearance-state safety hashes.

- Give the complete Arcana icon family a medieval heater-shield identity with engraved silver edging and crossed broadswords behind distinct application/file/device glyphs; apply the same motif to dynamic fallback sigils.
- Make idle/wait and selection cursor artwork byte-for-byte identical while retaining role-appropriate hotspots; keep the 30/60 px Hyprcursor and XCursor outputs.
- Build both Hyprcursor and legacy XCursor assets from the same SVG source files; install with official Arch rendering/generation tools only.
- Restore wallpaper-derived accents across GTK/Qt, Waybar, Fuzzel, SwayNC, Hyprland, Kitty, the full Arcana icon family, master crest and both cursor formats.
- Publish accents after committing the wallpaper; isolate consumer failures, serialize concurrent updates and keep the wallpaper change successful even if a theme consumer fails.
- Avoid desktop-wide restarts: use idempotent CSS writes, targeted Waybar/SwayNC style reloads, Lua `hyprctl eval` border updates and the dedicated Hyprcursor `setcursor` refresh.
- Retain immutable cursor SVG sources, rebuild 30/60 px XCursor/Hyprcursor assets transactionally, deduplicate repeated XCursor renders and skip unchanged palettes.
- Add `--refresh-palette` for safely reapplying the active wallpaper's accent after a theme deployment.
- Retry incomplete accent consumers on subsequent wallpaper timer ticks without re-applying the image, advancing its schedule or restarting the compositor.
- Add an Appearance setting to choose Dragon Talon, Royal Broadsword, Crowned Scepter or Scribe's Quill as the primary pointer; persist the selection and refresh XCursor/Hyprcursor transactionally.
- Extend wallpaper accent publication to the boot-safe SDDM snapshot; Ouroboros Glass recolors focus, selection and sign-in controls from validated local palette data with a crimson fallback.
- Give the cursor family a medieval arcane vocabulary: dragon talon, crowned scepter, quill, grimoire compass, royal gauntlets, broadsword resize marks and heraldic shield. Keep idle/wait and selection artwork byte-for-byte identical with role-specific hotspots.
- Include theme assets, cursor configuration, cache refresh, Flatpak read-only theme access, deployment rollback and verification in the mandatory installer.


## 1.4.0 — 125% desktop scaling with game-output safeguards

- Set the Hyprland fallback monitor scale to 1.25 while retaining the highest advertised physical display mode and refresh rate.
- Keep XWayland clients at 1:1 compositor scale to avoid fractional upscaling; legacy XWayland desktop applications may appear smaller.
- Preserve SDL Wayland mode emulation and scale-to-display hints so compatible games can request physical display modes.
- Keep saved Hyprland Studio monitor profiles authoritative and unchanged.
- Add regression coverage for the desktop scale, unchanged high-refresh selection, XWayland 1:1 setting and SDL physical-mode hints.


## 1.3.3 — Fix Image Viewer Trash confirmation

- Fix the confirmation dialog by constructing `Gtk.AlertDialog` through the PyGObject-supported GObject constructor and setting its message explicitly; the C varargs `.new()` constructor is not exposed to Python bindings.
- Add a GTK 4 runtime regression test for dialog construction, message, detail, buttons and safe defaults.


## 1.3.2 — Recoverable Image Viewer deletion

- Add a confirmed Move to Trash action for the currently displayed image, using the desktop Trash so images remain recoverable.
- Update the displayed image and folder navigation after a successful move; report Trash errors without falling back to permanent deletion.
- Add regression coverage for the Trash operation, confirmation requirement, failure behavior and image-sequence update.

## 1.3.1 — Folder-aware Image Viewer navigation

- When an image is opened from Thunar or another file manager, discover supported image files in the same folder automatically; the opened image remains selected.
- Navigate the folder's images with Previous/Next in natural filename order (for example, 1, 2, 10). Ignore non-image files and do not recurse into subfolders; accept a folder path directly as well.
- Add regression tests for folder discovery, selection preservation, natural ordering, direct-folder loading and subfolder exclusion.
- Fix H510-PRO verification when PipeWire lists an audio node before its parent device; retain exact USB-identity and software-mixer checks.

## 1.3.0 — Waybar audio controls and Image Viewer

- Remove RPCS3 from the fixed workstation application set, installer and required acceptance checks; the current set is 15 applications (12 official Arch packages and 3 Flathub fallbacks).

- Add a verified H510-PRO (`040b:0897`) WirePlumber software-mixer rule and safe final-output volume controller. It confirms the USB identity and active soft-mixer property before adjusting the H510 sink; other devices retain default-sink controls.
- Route Hyprland media keys and the Settings keybinding editor through the same bounded 0–100% controller.
- Make Power Menu, Settings, Wallpapers and Control Center single-instance GTK applications; repeated activations present the existing window.
- Add regression tests for the H510 safety gate, volume bounds, drop-in deployment and repeated application activation.

- Fix repeated Waybar audio popup launches by using a unique GTK application instance and re-presenting the existing popup.
- Combine default playback and microphone selection with each endpoint's live volume slider and mute switch in the Waybar popup; preserve hotplug refresh and safe error handling.
- Add a bundled GTK4 Image Viewer with multi-file navigation and original pixel-resolution reporting; deploy its launcher with the normal installer.
- Add regression coverage and update owner-authorized 1.3.0 scope, installation, usage and acceptance documentation.

## Previous stable release

### [1.2.3 — session-wide Wayland application compatibility](docs/releases/1.2.3.md)

Prefers GTK's native Wayland backend with X11 fallback, propagates the managed toolkit environment into user services and D-Bus activation, preserves Qt's compositor-driven scaling, and applies tested SDL Wayland display-mode hints without forcing Wine/Proton onto an opt-in backend. Includes regression coverage and troubleshooting documentation. Publication is gated on matching Portable Arch CI and Physical Arch Desktop CI results.

### [1.2.2 — complete fresh-install release](docs/releases/1.2.2.md)

Completes the unified fresh-install experience, including automatic Ouroboros Glass SDDM selection, graphical boot-target configuration, preserved existing greeter preferences, and final portable/physical validation. The owner confirmed the full feature set on a fresh installation on 2026-12-04.

## Previous releases

- [1.2.1](docs/releases/1.2.1.md)
- [1.2.0](docs/releases/1.2.0.md)
- [1.1.9](docs/releases/1.1.9.md)
- [1.1.8](docs/releases/1.1.8.md)
- [1.1.7](docs/releases/1.1.7.md)
- [1.1.6](docs/releases/1.1.6.md)
- [1.1.5](docs/releases/1.1.5.md)
- [1.1.4](docs/releases/1.1.4.md)
- [1.1.3](docs/releases/1.1.3.md)
- [1.1.2](docs/releases/1.1.2.md)
- [1.1.1](docs/releases/1.1.1.md)
- [1.0.7](docs/releases/1.0.7.md)
- [1.0.6](docs/releases/1.0.6.md)
- [1.0.5](docs/releases/1.0.5.md)
- [1.0.4](docs/releases/1.0.4.md)
- [1.0.0 — original stable-scope acceptance](docs/releases/1.0.0.md)

## Version source

The root `VERSION` file is authoritative. Public release tags use the `v` prefix and must point to the exact commit that passed both release-gating CI workflows.
