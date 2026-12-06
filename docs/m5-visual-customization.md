# M5 — Settings, Desktop Customization and Unified Appearance

**Current visual direction — Ouroboros Obsidian Dark.** The desktop has one fixed dark appearance, one Arcana icon family and wallpaper-derived accent tokens. Light/System theme selection and dual Waybar palettes are not supported. Settings retains Waybar module controls, Hyprland Studio, editable keybindings, audio device/profile controls, notification styling, Wi-Fi controls, SDDM theme preview/application and read-only Updates checks. The documented boundaries remain: advanced monitor/input editors and applying system/project updates are not part of this release. The Alpha/Beta implementation notes below are a historical development record; their earlier open-work statements describe those earlier milestones, not the current 1.0.0 release.

## Product direction

The project has one central **Settings** application. There is no separate Customization application. Customization is a primary area inside Settings, alongside system appearance, Waybar, Hyprland, audio, notifications and updates.

The **Wallpapers** application is separate and belongs to M6. It owns local wallpaper-folder selection, image rotation and wallpaper-derived color palettes. Settings may display the currently selected wallpaper folder and expose a shortcut to Wallpaper, but Wallpaper remains its own application and service.

The design should have the completeness and polish of established Hyprland dotfile distributions such as JaKooLit and HyDE: a deliberate desktop layout, modular configuration, useful presets, coordinated themes, keybinding guidance and user-accessible customization. Those projects are visual/architectural inspiration only; this repository must implement and license its own configuration, scripts, styles and assets.

## Settings application — required sections

### 1. Appearance

- One fixed **Obsidian Dark** preference, persisted per user and exposed to applications through the XDG Settings portal.
- The Settings UI must not offer System or Light modes. Startup repairs a stale external color-scheme preference to dark.
- Coherent project-owned GTK, Qt, Electron/Chromium, Flatpak, browser, Waybar, Fuzzel and notification styling wherever each application supports it.
- A common token system for backgrounds, foregrounds, surfaces, borders, focus, semantic status colors and accents.
- Wallpaper-derived accents are supplied by M6; the active image changes accent hue only, never the dark surface mode.
- Include a clear compatibility matrix. Applications with independent rendering engines may need their own setting, restart or documented exception.
- Keep the Control Center read-only. Settings is the user-facing configuration interface.

### 2. Waybar

A complete Waybar customization page, not just an audio switcher:

- One dark Obsidian panel theme with curated surface treatments; no light stylesheet or alternate theme selector.
- Multiple panel layouts and placement options, including top/bottom and supported side layouts.
- Configure height, spacing, module padding, corner treatment and typography.
- Choose icon styles (for example, Nerd Font symbols, Font Awesome where installed, or text/minimal glyph presentation).
- Choose from a curated list of installed fonts and configure font size.
- Configure the fixed project's supported modules: visibility, one of four curated order profiles or a custom sequence, grouping and presentation. Preserve the baseline status and safety modules.
- Apply Balanced, Compact, Metrics-focused or Minimal layout presets as starting points; presets preserve theme, typography, clock format and icon choices.
- Manually move managed modules earlier/later within their current left/center/right group using keyboard-accessible controls. Hidden modules cannot be reordered; unmanaged custom modules retain their original zone and relative order after managed modules.
- Configure clock format and useful module details without accepting arbitrary shell commands.
- Preview the selected style before applying it.
- Restore the project default Waybar layout with one explicit action.
- The audio module remains available and shows the active output and input. Device selection is a supported live WirePlumber operation.

Waybar surface treatments, icon styles and font settings must be stored as user preferences and rendered into one validated dark stylesheet. Do not overwrite hand-edited files silently.

### 3. Hyprland

Build a genuinely customized, modular Hyprland desktop configuration comparable in completeness (not copied implementation) to JaKooLit/HyDE.

Settings should eventually expose safe, understandable controls for:

- Desktop visual themes and accent-aware window borders.
- Gaps, borders, rounding, opacity, shadows and blur.
- Animation presets and reduced-motion behavior.
- Dwindle/master layout preferences and workspace behavior.
- Window rules and application-specific behavior through validated, curated choices.
- Monitor selection and supported mode/scale options based on actual connected hardware.
- Keyboard layout, repeat rate and input preferences.
- Keybindings, with searchable editable shortcuts, validation, immediate apply, a dated backup and automatic rollback if Hyprland cannot reload.
- Startup applications and supported session components.
- Hyprlock appearance and manually invoked lock behavior.

Configuration architecture:

- Split the generated desktop configuration into understandable, version-controlled modules rather than growing one opaque file.
- Separate project defaults, theme tokens, hardware-specific settings and user overrides.
- Keep monitor connector/mode settings hardware-aware; never blindly apply the reference DP-2 mode to an unknown display.
- Validate generated configuration before activation. Apply with a transaction: preserve the last known-good configuration, atomically publish the new one, test/reload, and offer rollback if validation or reload fails.
- Do not add automatic idle lock or screen-off behavior. hypridle stays excluded unless the user changes this explicit requirement.
- No arbitrary command execution through UI text fields. Only fixed, validated settings and allowlisted application actions.

### 4. Audio

- Display currently active playback output and microphone/input.
- Enumerate current WirePlumber devices and allow switching with wpctl set-default.
- Confirm the new selection and refresh the panel status.
- Do not restart PipeWire/WirePlumber or move existing streams silently.
- Optional Waybar controls: output volume level, volume up/down, output mute, microphone mute and a compact input/output level meter. These are optional additions after basic routing is reliable.
- Clearly distinguish default-device selection from moving an already-running application's stream.

### 5. Notifications

- Keep SwayNC as the notification daemon for the current desktop foundation.
- Add coordinated light/dark notification-center and notification-popup styling.
- Sync notification colors, surface, border, typography and icons to the active global appearance and wallpaper accent tokens.
- Keep notification actions and dismissal behavior accessible.
- Provide bounded Settings controls for corner radius, border width, padding, font size, spacing and background opacity, with a local preview and restore defaults.
- Preserve user-authored SwayNC CSS outside the generated block and reload CSS only when the existing daemon is running.
- Do not introduce a second notification daemon.

### 6. SDDM login screen — implemented Settings integration

**Settings → Login Screen** now provides a bounded editor for the installed SDDM greeter:

- Lists only real installed themes under `/usr/share/sddm/themes`. It does not discover, download or install themes.
- **Preview theme** launches the installed `sddm-greeter --test-mode --theme …` process. It never starts, stops or reloads the live SDDM daemon.
- Offers installed Fontconfig font families, installed Xcursor themes and a cursor-size range of 16–64.
- Enables the optional PNG/JPEG/WebP background picker only when the selected theme's declared configuration contains a `background` key. The selected file must be owned by the invoking user and stored inside that user's home; symlinks and `/mnt/storage` are rejected. The helper copies the image to a greeter-readable path under `/var/lib/sddm/ouroboros` and changes only that theme's `theme.conf.user` background entry.
- Apply writes only `/etc/sddm.conf.d/90-ouroboros.conf` with the SDDM `[Theme]` keys `Current`, `Font`, `CursorTheme` and `CursorSize`. It does not edit the main SDDM configuration or other drop-ins.
- Apply and Restore use a root-owned helper invoked through Polkit. The helper has no command, file-path or arbitrary INI input interface; it rechecks installed theme/font/cursor resources and image ownership, retains the original baseline and dated backups, and refuses to overwrite managed files changed outside Ouroboros.
- **Restore previous settings** restores the pre-Ouroboros SDDM files and removes only managed backgrounds. It leaves unrelated SDDM configuration intact.

The root helper is installed by the full Ouroboros installer. On an existing installation, install it once from the repository clone with `sudo bash scripts/install/install-sddm-helper.sh --apply`. The normal user-level Settings deployment bundles the controller; it does not run as root.

No automatic login, user/session selection, authentication policy, display-server setting or SDDM-service restart is exposed. Changes take effect the next time the greeter starts; the current desktop session is never terminated. Physical theme preview and next-greeter visual acceptance remain owner-operated checks.

### 7. Updates

A Settings Updates page is a desired feature:

- Show installed project version, available project release and concise release notes.
- Provide a safe project update path with pre-update configuration snapshot, transactional deployment, validation and recovery information.
- Show Arch package updates and Flathub application updates as distinct sources; preserve the native-first policy and never introduce AUR.
- Separate checking from applying. Never silently update, reboot or restart the desktop.
- The current Updates page performs read-only checks for published GitHub releases (including prereleases), Arch packages and Flatpak applications. Arch checks use checkupdates and do not refresh the live package database. Applying updates remains unavailable until the explicit-authorization and recovery workflow is complete.
- Require explicit user confirmation before system package changes; use the system's normal authorization path rather than embedding credentials or running the Settings app as root.
- Present a clear summary of changes, failure state and recovery options.
- Preserve the existing private package inventory and project-update journal. The tool must not claim whole-system rollback.

## Alpha.75 — central Settings navigation shell

The GTK4 application now opens as one central Settings window with a persistent sidebar and six named sections: Appearance, Waybar, Hyprland, Audio, Notifications and Updates. Existing functional appearance and audio controls live on their own pages. The Waybar page identifies the starter theme/audio foundation and the next editor work; Hyprland, notification synchronization and the graphical Updates center are explicitly informational placeholders rather than pretend controls.

The navigation model is toolkit-independent and tested independently. It is included in the content-addressed user-level deployment bundle. The shell does not execute arbitrary commands, change privileged system state or apply any of the not-yet-implemented sections. The M4 Control Center remains read-only and separate.

This is the first M5 delivery slice, not completion of M5. CI and physical GUI acceptance are still required.

## Initial Alpha.74 implementation

The current branch contains the first foundations:

- A user-level GTK4 **Settings** application shell.
- Per-user System/Light/Dark controller and appearance state.
- GTK3 preference handling and GTK4 system preference publication through GSettings/portal.
- Qt5/Qt6 palette integration when the official platform-theme tools are available.
- Initial light/dark Waybar and Fuzzel styles.
- Waybar playback-output and microphone selector using WirePlumber.
- A user-local, content-addressed Settings bundle and installer deployment path with backups.
- Tests for appearance state, rollback, audio list parsing, stale device selection, settings deployment and protected-path behavior.

This remains a partial Settings experience. The initial Waybar Studio core editor is now implemented as described in Alpha.83, but the complete theme gallery/layout presets and advanced module editor are not finished. The modular Hyprland profile editor, broader font/icon catalog, notification synchronization and Updates page remain to be built. Automated Physical CI passed, while fresh live GUI acceptance of the latest Settings/Waybar interface remains outstanding.


## Alpha.105 — custom Waybar module ordering

Waybar Studio now persists an explicit ordering of all six supported managed modules. The existing four ordering profiles remain available as starting points; selecting a profile loads its sequence, while custom order enables per-module Move earlier/Move later controls.

- Reordering is limited to the module's current visible group (left, center or right); it never moves a module between groups.
- Hidden optional modules cannot be reordered until made visible.
- The in-app preview renders the exact selected sequence before Apply.
- Unmanaged custom modules remain in their original group and relative order after the managed modules.
- Preference schema 5 records the custom sequence. Existing schema 1–4 preferences migrate without losing their previous ordering profile.
- The renderer validates that the sequence contains every supported managed module exactly once and that every entry is a string. Invalid, duplicate, unknown or malformed entries are rejected before any user file is changed.
- Apply retains the existing multi-file staging, private preference file, dated backups, rollback and reload behavior.

This uses explicit keyboard-accessible ordering controls rather than a mouse-only drag interaction.

## Alpha.83 — Waybar Studio core editor

The Waybar Settings page now provides a real, bounded editor rather than a placeholder:

- Choose the active Waybar palette as **Follow system**, **Light** or **Dark**. Follow-system mode generates separate light and dark stylesheets while keeping an active fallback stylesheet; explicit Light/Dark applies the chosen palette to both variants.
- Select bar placement at the top, bottom, left or right. Thickness maps to the Waybar height for horizontal bars and width for vertical bars.
- Adjust inter-module spacing, select an installed font from a curated fontconfig-backed list and set font size.
- Select text icons or Nerd Font CPU/memory glyphs only when a supported Symbols Nerd Font is installed.
- Place workspaces, clock, CPU, memory, audio selector and system tray in the left, center or right group. CPU, memory and tray can also be hidden. Workspaces, clock and audio remain required and cannot be disabled.
- Choose among curated 12-hour, 24-hour, compact 24-hour and long 24-hour clock formats; arbitrary format strings are not accepted.
- Existing Alpha.83 schema-1 preferences migrate to schema 2 on read, preserving theme, geometry, typography, icon style and the prior optional-module visibility.
- Preview a compact bar sample inside Settings before applying. The sample is intentionally not a live Waybar overlay.
- Apply validated settings or restore project defaults. The controller stores user preferences under the user's XDG config directory, validates the supported project JSON configuration, preserves unknown module entries, and refuses JSONC comments/unsupported hand-edited syntax instead of rewriting them.
- Config, active stylesheet, light/dark stylesheets and preference state are staged and published together. Existing regular files receive dated backups; failed publication rolls back already-published files. Apply asks an existing Waybar process to reload with SIGUSR2 and never restarts PipeWire/WirePlumber or moves streams.
- A saved Waybar-specific Light/Dark override survives changes to the global Appearance page. Follow-system mode updates its active stylesheet while preserving typography and optional module settings.

The supported position values and light/dark stylesheet names follow Waybar's configuration and styling interface. The current editor is deliberately a core slice: drag-to-reorder within a group, additional layout presets, icon/font catalog expansion, padding/corner controls and multi-layout templates remain subsequent work. The entire Waybar page is therefore not yet declared complete.

The Settings deployment bundle now includes `scripts/settings/waybar.py`. Unit coverage validates preference schema/ranges, font and icon availability gates, required module placement, duplicate-module rejection, curated clock formats, schema migration, preservation of unmanaged entries, horizontal/vertical placement, coordinated theme variants, user backups, protected-path rejection, no-overwrite behavior on unsupported JSONC input and rollback after a partial multi-file publication.

## Alpha.85 — Waybar spacing and shape controls

Waybar Studio now exposes two additional bounded appearance controls inside the existing Settings application:

- **Module padding:** horizontal spacing inside workspace buttons, clock, CPU, memory, audio and tray modules (0–24 px).
- **Corner radius:** consistent corner treatment for managed modules and tooltips (0–24 px).
- The in-window preview reflects the selected padding and radius before Apply.
- Both values are stored in preference schema 3. Existing schema-1 and schema-2 settings migrate on read with safe defaults; unrelated saved fields remain rejected.
- Apply renders the selected values into both light and dark theme variants when Follow system is enabled, and retains the existing staged multi-file publication, dated backups, rollback and Waybar reload boundary.
- Tests cover range validation, generated CSS, persistence and older preference migration.

This is a focused styling addition. It does not introduce arbitrary CSS, shell commands, new services or privileged operations.

## Alpha.86 — Hyprland Studio core controls

The Hyprland page is no longer an informational placeholder. It now exposes a deliberately bounded first slice:

- Choose **Dwindle** or **Master** tiling layout.
- Adjust inner gaps (0–20 px), outer gaps (0–40 px), border width (0–6 px) and corner radius (0–24 px).
- Adjust active and inactive window opacity from 0.60 to 1.00 in 0.05 increments.
- Preview active/inactive window styling inside Settings before applying.
- Apply writes a dedicated user-local Lua module containing only allowlisted values. The tracked base config optionally loads this module through Lua `require`; an absent module leaves project defaults intact.
- After writing, the controller reloads Hyprland and queries all seven live options through `hyprctl getoption`. A mismatch or reload failure restores both the previous module and saved preference state, then attempts to reload the prior configuration.
- Preferences and the module are user-local, permission-restricted and protected by dated backups. Symlinks, paths outside the user's home and `/mnt/storage` are rejected.
- The controller does not expose monitor, keyboard, startup, keybinding, idle or lock controls and does not accept arbitrary Lua or shell text.

This is the first safe editor slice. Animation presets, modular monitor/input configuration, keybinding editing/reference and broader window behavior remain separate work.

## Delivery sequence

The Settings application should grow in independently testable slices:

1. **Settings shell:** sidebar navigation, pages, shared design tokens, user preference storage, preview and reset/recovery actions.
2. **Appearance engine:** System/Light/Dark, GTK/Qt portal integrations, compatibility reporting and shared accent tokens.
3. **Waybar Studio:** preset themes, layout/position, modules, icon styles, installed-font picker, font size and safe preview/apply/restore.
4. **Hyprland Studio:** modular configuration generator, visual presets and safe controls for layout, gaps, borders, animation, workspace, input, monitor and keybinding settings. Validation and rollback are mandatory before activation.
5. **Audio and notifications:** robust device switching first; then optional output/input level display, output mute and microphone mute. SwayNC styling follows the global appearance and wallpaper accent tokens.
6. **Updates:** project-release checking, changelog view, Pacman and Flathub update summaries, explicit apply confirmation, configuration snapshot and recovery result.

Each slice must have a documented preview, a safe apply path, user preference persistence and a restore/default action. The UI must never expose arbitrary shell command fields. The Control Center remains read-only.

## Visual system

Project-owned palettes must continue to exclude yellow, orange and brown. Preferred colors are black, white, blue, purple and red; green is allowed where semantically appropriate.

The system should use shared tokens rather than separately hardcoding each app's palette. M6 wallpaper colors may change the accent tokens, but contrast, foreground readability, focus visibility and the user's chosen light/dark mode remain authoritative. If a selected wallpaper's dominant color is prohibited or fails contrast, select another eligible color or a safe derived alternative.

## Acceptance checklist

Use the [M5/M6 Interactive Desktop Acceptance runbook](qa/m5-m6-desktop-acceptance.md) for the physical Settings, Hyprshot, Wallpapers, cross-application palette and timed-rotation checks. These owner-operated checks are separate from CI.

- [x] Standalone Customization application removed from the design; one Settings application is the destination.
- [x] Settings has a tested seven-section sidebar/navigation model for Appearance, Waybar, Hyprland, Audio, Notifications, Login Screen and Updates; post-install GUI launch and visual acceptance remain a separate physical gate.
- [x] Login Screen discovers installed SDDM themes, launches isolated test-mode preview, validates fonts/cursors and conditionally exposes a theme-declared background option.
- [x] SDDM Apply/Restore use a fixed root-owned Polkit helper, dedicated configuration drop-in, managed theme background override, original-state restoration and dated backups; no authentication or SDDM service restart controls are exposed.
- [ ] Owner confirms a representative installed theme preview and the applied theme/background at the next greeter start; authentication and normal login remain unchanged.
- [ ] System/Light/Dark survives logout/reboot and the portal publishes the selected preference.
- [ ] GTK3/4, Qt5/6, Electron/Chromium, Flatpak and browser representatives are tested in both modes.
- [x] Core Waybar Studio controls support panel position/thickness/spacing, module placement (left/center/right), optional CPU/memory/tray visibility, curated 12h/24h clock formats, installed-font selection, font size, text/Nerd Font mode when available, module padding, corner radius, in-app preview, apply and restore defaults.
- [x] Waybar module order can be customized within each visible group through accessible Move earlier/Move later controls; presets remain available and unmanaged custom modules are preserved.
- [x] Four neutral Waybar surface styles (Capsule, Minimal, Flat and Translucent) can be previewed, applied and restored; they never provide chromatic accent colors.
- [ ] Expanded icon/font catalog and additional curated layout templates can be changed and restored.
- [ ] Audio input/output selector is tested on the physical H510-PRO and any other available devices.
- [ ] Optional audio level meter and output/microphone mute controls are implemented and tested.
- [x] Hyprland Studio core editor provides bounded Dwindle/Master, gaps, border, rounding and opacity controls with preview, transactional module deployment and active-value verification.
- [x] Hyprland Studio provides Balanced, Expressive and Reduced motion presets, a fixed easing curve, bounded 300–1500 ms duration and schema-1 preference migration with safe apply/rollback.
- [ ] Expanded Hyprland modular configuration for monitor/input profiles and keybinding editing/reference passes physical testing.
- [x] SwayNC bounded styling controls (radius, border, padding, font, spacing and opacity) are available in Settings with preview, apply and restore defaults.
- [ ] SwayNC light/dark and wallpaper accent synchronization passes live-session visual acceptance without duplicate notification services.
- [x] Updates page checks GitHub releases, Arch packages and Flathub applications separately without making changes.
- [ ] Explicit update apply uses pre-change inventory, full Arch upgrade, normal authorization and documented recovery boundaries.
- [ ] No yellow/orange/brown is introduced to project-owned colors.
- [ ] No screen-off or inactivity-lock behavior is added.
- [ ] Control Center remains read-only.
- [ ] /mnt/storage remains inaccessible to project operations.

## References and inspiration

- JaKooLit Arch-Hyprland: https://github.com/JaKooLit/Arch-Hyprland
- HyDE Project: https://github.com/HyDE-Project/HyDE
- HyDE documentation: https://hydeproject.pages.dev/en/
- XDG Desktop Portal Settings: https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.Settings.html
- GTK documentation: https://docs.gtk.org/gtk4/
- Waybar documentation: https://github.com/Alexays/Waybar
- WirePlumber wpctl: https://pipewire.pages.freedesktop.org/wireplumber/tools/wpctl.html


## Alpha.106 — searchable read-only Hyprland shortcut reference

Hyprland Studio now includes a searchable **Keyboard shortcuts** reference generated from the tracked `config/hyprland/hyprland.lua` profile.

- Lists all 29 supported shortcuts: application launch, window close/float, directional focus, workspace switching and moving windows between workspaces.
- Uses the configured main modifier and the configured terminal, file manager and launcher names rather than hardcoded labels.
- Searches case-insensitively across shortcut, action and category.
- The parser accepts only the known, explicitly supported configuration patterns and fails closed if required bindings or the workspace loop change.
- A symlink, non-regular file, oversized config or unsupported modifier blocks the reference with a controlled message.
- The feature is strictly read-only: it does not register keyboard hooks, capture input, write configuration, execute commands or reload Hyprland.
- The parser is bundled into the content-addressed user-level Settings deployment and covered by tests for completeness, dynamic labels, search, malformed config and symlink refusal.

This is reference and discoverability work only. Safe keybinding editing, preset-based customization and monitor/input editors remain future work. Alpha.106 exact-head Physical CI #46722492803 passed; physical GUI acceptance remains open because automated coverage does not prove Wayland visual behavior.


## Alpha.106.1 — GTK application startup correction

The Settings application now passes its real process argument vector to `Gtk.Application.run` instead of an empty list. The prior empty argument list caused the process to exit immediately without presenting the Settings window. A source-level regression assertion guards the GTK startup call. Exact-head Physical CI #46725733380 passed; the owner still needs to confirm the Settings window opens in the active session.


## Alpha.107 — expanded Waybar and anchored audio device dropdown

Waybar Studio now offers a substantially richer desktop panel using native Waybar modules and the project's own safe customization model.

### Module catalogue

The 16 selectable elements are:

- **Desktop:** application launcher, Hyprland workspaces, active-window title and MPRIS media player
- **System:** CPU utilization, memory use, thermal-zone temperature and root-filesystem usage
- **Connectivity:** network status/throughput and Bluetooth state
- **Session:** audio devices, SwayNC notifications/Do Not Disturb, keyboard layout, manual idle inhibitor and system tray

Every element has an understandable label in Settings. Optional elements can be hidden; remaining elements can be placed in the left, center or right group. Four curated ordering/layout presets remain, while Custom order can move any visible managed item within its existing group. The preview uses the expanded module catalogue before Apply.

The disk module is intentionally pinned to `/`; it never scans or displays `/mnt/storage`. No battery or backlight module is enabled by default on this desktop workstation. The idle inhibitor is a manual presentation/keep-awake toggle only; this change does not add an idle lock, screen-off action or `hypridle`.

The default arrangement puts launcher/workspaces/window title on the left, media/clock in the center and system/connectivity/audio/notification/tray indicators on the right. Users can change all optional visibility, zone placement and ordering from Waybar Studio.

### Audio device dropdown

The audio indicator continues to show the active playback output and microphone. Clicking it opens one compact device list anchored to the active Waybar edge. Playback rows are labelled `OUTPUT`, microphone rows `MIC`, and current defaults are marked. Selecting an item immediately validates the current PipeWire/WirePlumber device list and changes only that device kind's default; it does not move existing application streams or restart audio services.

The popup uses Fuzzel's documented screen anchors and edge margins, derived from the installed Waybar position and thickness. It is a small layer-shell popup attached visually to the bar—not a separate Settings, pavucontrol or audio mixer window. Selecting a device uses one menu invocation instead of the previous category-then-device two-stage flow.

### Migration and safety

- Preference schema 6 expands the managed sequence from six to 16 module keys and migrates saved preference schemas 1–5.
- Earlier layout, appearance, font, clock and module choices are retained where they map to the new catalogue; new elements receive safe project defaults.
- Existing user-defined Waybar modules/configuration remain unmanaged and are preserved during the config merge and transactional Apply.
- Waybar theme generation and wallpaper-derived accents cover the new module selectors, while the global Light/Dark preference remains authoritative.
- All new modules use Waybar's installed native feature set; the fixed native-first package policy and AUR prohibition are unchanged.
- Network/system metrics are display-only. The disk module monitors only `/`; no new service or storage access is introduced.
- Tests cover the 16-module catalogue, preferences/migration, placement, reordering, deployment, audio dropdown anchoring and single-stage output/input selection.

Alpha.107 exact-head automated Physical CI and live-session acceptance are required before this milestone is declared accepted.


## Alpha.107.1 — compatibility and popup-path correction

The first Alpha.107 CI run reported six test failures. Alpha.107.1 addresses all six without reducing the feature scope:

- Restore the established 10 px default module padding; curated compact/metrics presets can still choose tighter or roomier spacing.
- Keep the original wallpaper accent selector for clock/audio while also styling the new MPRIS, notification and network indicators.
- Align the Fuzzel anchoring test with the two-space visual separator before the numeric PipeWire device ID.
- Harden Waybar popup positioning: use only an absolute user-owned XDG config path, reject symlinks and paths outside the home directory, and fall back safely to the top edge when no valid Waybar config is available.

The follow-up Alpha.107.2 exact-head Physical CI run #46729995104 passed all 351 tests and the full validation workflow.


## Alpha.107.2 — audio popup import correction

The Alpha.107.1 physical CI run exposed a missing standard-library `os` import in the safe Waybar popup-position helper. The import is now present; no behavior or path policy changes. Exact-head Physical CI run #46729995104 passed **351 tests**, manifest and source checks, shell syntax, installer dry-runs, read-only host package verification and wallpaper live-session readiness.


## Alpha.107.3 — persistent audio device names

Persistent friendly names for playback outputs and microphone inputs were introduced. Alpha.108.0 relocates their editing controls from Waybar into Settings → Audio.

- Friendly names were initially introduced in the Waybar menu; Alpha.108 moves all editing into Settings → Audio. The bar is now switch-only.
- Names are stored per user in the XDG config folder at $XDG_CONFIG_HOME/arch-hyprland-desktop/audio-device-aliases.json (or ~/.config/arch-hyprland-desktop/audio-device-aliases.json) with mode 0600.
- Aliases are keyed by device direction and the stable PipeWire node name, not the ephemeral numeric object ID. The object ID is revalidated before a menu action.
- Friendly names appear in Settings device lists, the compact Waybar dropdown and the status tooltip. The hardware name remains available in Settings as secondary context when an alias is active.
- Restoring the hardware name deletes only that alias. Neither renaming nor resetting modifies PipeWire/WirePlumber node properties, defaults, active streams or services.
- Input is bounded to 48 printable characters. Alias storage rejects symlinks, non-user-owned directories/files, non-regular files, oversized JSON, out-of-home XDG paths and /mnt/storage; writes use a private temporary file and atomic replacement.
- Tests cover alias persistence/permissions, stable identity, rename/reset actions, input validation and anchored prompts.

This remains user-level configuration. It does not add dependencies, services, privileged operations or access to the data drive.


## Alpha.108.0 — Settings-owned audio names and visual Waybar refresh

### Audio names belong in Settings

Friendly-name management is now presented only in **Settings → Audio**:

- Each playback output and microphone has its own friendly-name field, **Save name** action and **Restore hardware name** action.
- Changing the selected device updates the matching name field. Device lists show the friendly name first and the hardware name as secondary context when an alias exists.
- Aliases remain private per-user values keyed by direction and stable PipeWire node name; safe storage, atomic writes and path restrictions are retained.
- The underlying PipeWire/WirePlumber node properties are never renamed.

The Waybar popup is intentionally a small switcher. It contains only concise **OUT** and **MIC** rows, marks current defaults and changes the selected default. It has no rename/reset actions or text-entry prompts.

### Waybar visual refresh

The shipped light and dark styles now use an original grouped-capsule treatment inspired by the layout flexibility and refined module styling demonstrated by HyDE and JaKooLit:

- Dark and Light themes now define monochrome black/gray/white surfaces only. They contain no preset blue, purple or other chromatic accent hues.
- The current wallpaper supplies every chromatic highlight: focused workspace, launcher, clock, media, audio, status modules, borders and tooltips.
- Workspaces use a rounded container with a clear focused state; launcher, clock, media, system indicators, audio and tray use coordinated compact surfaces.
- Module labels are shorter and more icon-led while tooltips retain detailed information.
- Audio is reduced to a discrete musical-note indicator; the tooltip still shows active friendly output and microphone names.
- Wallpaper-derived accents are the only source of Waybar chromatic color. System/Light/Dark mode controls only neutral surfaces and readable foregrounds; changing wallpaper changes the entire accent layer.
- No yellow, orange or brown has been introduced.

The visual files are original project styling, not copied JaKooLit or HyDE assets. Existing module visibility/order controls, user configuration preservation, backups and rollback remain in place.


## Alpha.108.1 — wallpaper-only Waybar accent colors

Waybar no longer contains a predefined blue/purple accent theme. Both Light and Dark base styles are monochrome:

- Dark uses neutral charcoal/gray/white surfaces.
- Light uses neutral white/gray/black surfaces.
- Neither base stylesheet defines a chromatic accent color.

When Wallpapers applies an image, its extracted palette becomes the sole source of chromatic Waybar colors. The accent layer recolors the focused workspace, hover state, launcher, active window, clock, media, audio, notification/session indicators, metric/connectivity modules, tray borders and tooltips. Secondary eligible colors are taken from the same image when available.

The wallpaper engine no longer injects a fixed blue/purple pair when no eligible image hue exists. Instead, it derives a neutral grayscale fallback from that image's average luminance; if the image has only one eligible accent, that same image color fills both accent roles. Yellow, orange and brown remain excluded.

The current System/Light/Dark selection still owns surface polarity and readable foregrounds. Wallpaper changes update accents without changing that mode. Contrast-safe text shades and neutral surfaces are computed from the wallpaper tokens at render time.

Regression tests verify monochrome base themes, wallpaper-dependent color changes, image-derived neutral fallback behavior, one-color wallpapers and prohibited-hue rejection.


## Alpha.108.2 — live acceptance of neutral wallpaper palettes

The read-only Wallpaper live-session checker now recognizes grayscale palette values only when the palette explicitly marks \`fallback_used: true\`. The shared appearance bridge preserves these image-derived neutral tokens exactly instead of deriving a second, different grayscale pair. A neutral fallback therefore remains consistent between Wallpapers, Waybar, GTK, Fuzzel, SwayNC and Hyprland.

Regression coverage now includes a complete read-only Wallpaper acceptance run using a wallpaper without eligible chromatic hues.


## Alpha.109.5 — neutral Waybar surface-style gallery

Settings now offers four previewable surface treatments for the Waybar: Capsule (the existing default), Minimal, Flat and Translucent. These change only surface opacity, border and corner treatment; they do not add or replace accent colors. The active wallpaper remains the sole source of chromatic tokens, with neutral grayscale fallback when appropriate. The preference store advances to schema 7 and migrates schema 1–6 without losing existing layout, typography, module or wallpaper-related preferences. Rendering remains bounded and part of the existing multi-file backup/rollback transaction. Exact-head Physical CI and interactive Wayland visual acceptance are required before this slice is accepted.
