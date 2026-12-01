# M5 — Visual Customization and Unified Application Appearance

**Status:** Alpha.74 implementation in progress; CI and physical acceptance pending  
**Target:** Arch Linux + Hyprland, one fixed workstation installation  
**Design principle:** One coherent desktop identity, with the strongest reliable cross-application synchronization the Linux application/toolkit ecosystem permits.

## Product goal

Provide one obvious desktop-level appearance control with three modes:

- **System** — follow the session's preferred appearance.
- **Light** — request a light appearance globally.
- **Dark** — request a dark appearance globally.

A change should update the desktop shell and every application that supports the relevant system or toolkit preference. The target is a consistent visual language across GTK, Qt, Electron/Chromium, Flatpak applications, browsers, Waybar, Fuzzel and project-owned tools.

The project must not claim that arbitrary applications can be forcibly recolored. Some applications own their UI renderer, ship fixed styling, expose their own theme setting, or do not implement system appearance notifications. Those applications receive a supported app-specific integration where practical; otherwise the limitation is documented and the application is left stable rather than patched invasively.

## Appearance architecture

### One source of truth

The desktop appearance controller will own a single persisted preference and apply it through supported host integration points. The XDG Desktop Portal Settings interface exposes the standardized `org.freedesktop.appearance/color-scheme` preference to applications (0 = no preference, 1 = dark, 2 = light). It is a read interface for applications, not a general-purpose write API; the desktop controller must update the host settings backend which publishes the preference.

The installed `xdg-desktop-portal-gtk` backend integrates with GNOME GSettings schemas. The initial implementation should validate that the host's `org.gnome.desktop.interface` settings are persisted and that the selected value is actually visible through the portal. Do not assume that writing a GSettings key alone proves downstream applications received it.

### Toolkit coverage

| Application family | Planned integration | Expected coverage |
|---|---|---|
| GTK 4 / libadwaita | Publish system color-scheme preference; verify portal delivery and GTK settings behavior | Strong for apps that follow GTK/system preference |
| GTK 3 | Set a matching installed GTK theme name as well as the system preference | Strong where the selected GTK theme supports both variants |
| Qt 5 / Qt 6 | Select and configure a supported Qt platform-theme/style integration; verify each Qt major version | Best effort; app and Qt plugin dependent |
| Electron / Chromium | Publish the system preference; use the application's supported system-theme mode | Best effort; app must honor Electron `nativeTheme` or equivalent |
| Flatpak | Ensure the host appearance preference is available through the portal and validate each sandboxed app | Same as the toolkit used by the app; sandboxing does not guarantee theme support |
| Browsers and web content | Use system preference / `prefers-color-scheme`; browser and website controls remain authoritative when explicitly overridden | Best effort |
| Project-owned GTK apps | Follow the shared system preference and shared palette tokens | Required |
| Waybar, Fuzzel and shell components | Load matching light/dark variants from the same project design tokens | Required |
| Independent renderers (for example Steam UI, REAPER themes, games and some launchers) | Use documented app-specific options/presets when available | Per-app; no forced recoloring |

GTK 4.20 introduced the `gtk-interface-color-scheme` setting. On GTK versions or applications that do not consume it, the system must use their supported GTK theme mechanism. Electron exposes a `nativeTheme` API with `system`, `light` and `dark` sources, but the application must implement the behavior. Qt uses its platform integration/theme plugin layer; a single Qt environment variable is not proof that every Qt application will use the same colors.

## Shared visual language

Both appearance modes will be designed as two variants of the same system, not unrelated themes. They should share:

- typography scale and font choices;
- icon family and icon sizing;
- spacing, corner radius, border and focus treatment;
- window, panel, menu, tooltip and notification styling;
- a consistent accent palette and semantic status colors;
- consistent control states, including hover, active, disabled and keyboard focus.

Palette constraints for all project-owned themes and theme discovery: **exclude yellow, orange and brown**. Prefer black, white, blue, purple and red; green may be used where semantically appropriate. Do not use color alone to convey status; retain readable labels, shapes and adequate contrast.

The wallpaper system remains M6 and must not be a dependency for M5 global theme switching. Wallpaper-derived accent colors may be evaluated later, but they cannot override the user's selected light/dark mode or the fixed palette exclusions.

## User interface and safety

- Add the global appearance selector to a dedicated user-level Customization/Appearance interface.
- Keep the existing Control Center strictly read-only; do not turn it into a settings writer or privileged administration surface.
- Theme changes must be reversible and persisted per user.
- Do not install a complete desktop environment, replace Hyprland, or add KDE/GNOME shells to obtain appearance controls.
- Do not use root, sudo, pkexec or privileged services for user theme changes.
- Do not overwrite application-specific themes or user preferences without a clearly defined backup and recovery path.
- Prefer official Arch repository packages. AUR and third-party native repositories remain forbidden. Any added package must pass official repository/source preflight and tests before it enters the fixed installer manifest.
- Avoid broad environment-variable overrides that break Flatpak, Steam runtime, REAPER, plugin hosts or mixed Qt/GTK applications.

## Compatibility tiers and honest reporting

Each application in the fixed application manifest will receive a recorded theme-compatibility result:

1. **Global-follow:** changes with the global preference and updates live or after a documented restart.
2. **Toolkit-follow:** follows after its toolkit integration is configured; restart behavior is recorded.
3. **App-specific:** matches through an explicit in-app theme or shipped preset, without disabling the global preference for other applications.
4. **Exception:** cannot be made consistent safely; the limitation and recommended stable setting are documented.

M5 acceptance requires the global setting to persist across logout/reboot, the portal to report the correct preference, and representative GTK 3/4, Qt 5/6, Electron, Flatpak, browser, Waybar and project-owned applications to be tested in both light and dark modes. Every app-level exception must be listed; do not claim universal coverage from one GTK window.

## Related desktop customization request

Add Waybar audio input/output device controls as a separate functional item within the customization work:

- show the active playback output and microphone/input;
- allow switching to another currently available PipeWire/WirePlumber device;
- apply routing changes immediately without restarting Hyprland or PipeWire;
- show clear feedback when a device disappears or cannot be selected;
- do not silently change the default device on install;
- test with the workstation's headset and other connected audio devices.

This feature is separate from theme propagation and has its own runtime acceptance.

## Proposed implementation sequence

1. Inventory current application toolkit/renderer types and current appearance delivery on the fresh physical installation.
2. Implement and verify one persisted system/light/dark preference through the XDG portal backend.
3. Add GTK 3/4 theme variants and a small cross-version GTK test matrix.
4. Implement Qt 5/6 integration with official packages only, then test existing Qt applications.
5. Test Electron/Chromium and Flatpak applications; use only supported app-level controls.
6. Apply the same project tokens to Waybar, Fuzzel, notifications and project-owned apps.
7. Build the dedicated Customization UI and add a compatibility matrix with reversible settings.
8. Implement and separately test the Waybar audio device selector.

## Acceptance checklist

- [x] One persisted System / Light / Dark preference is implemented with private per-user state; physical persistence verification remains pending.
- [x] The controller reads back the standardized XDG portal color-scheme value; physical portal verification remains pending.
- [ ] GTK 3 and GTK 4 variants follow the global setting.
- [ ] Qt 5 and Qt 6 representative apps follow or have documented app-level exceptions.
- [ ] Electron/Chromium and Flatpak representatives follow or have documented app-level exceptions.
- [ ] Browsers, Waybar, Fuzzel, notifications and project-owned apps match the shared visual language.
- [ ] Changing the mode does not break audio, portals, Steam, REAPER, plugins or the Hyprland session.
- [ ] Light/dark contrast, keyboard focus, text readability and reduced-motion/accessibility behavior are checked.
- [ ] No yellow/orange/brown is introduced into project-owned palettes.
- [ ] The Control Center remains read-only.
- [x] Waybar audio input/output selector and isolated routing tests are implemented; physical routing acceptance remains pending.
- [ ] Unsupported applications and restart requirements are documented honestly.

## Alpha.74 first implementation

The first implementation is now present on the M5 branch:

- A separate GTK4 Customization application provides System / Light / Dark appearance controls and playback-output/microphone selectors. The existing Control Center is unchanged and remains read-only.
- The appearance controller stores the user's original GSettings and GTK3/Qt configuration snapshots in a private mode-0600 file under XDG state. It changes the GNOME desktop color-scheme preference, configures GTK3 preference files, and writes Qt5/Qt6 custom palettes where the respective official platform-theme tools are available. Switching to System restores only files still matching the hash last written by this controller; if a user edited a managed file independently, the controller refuses to overwrite that edit.
- Generated Qt palettes live under the private XDG state directory, not in user-owned theme folders. Existing qt5ct/qt6ct configuration sections are preserved. Qt platform themes are selected using the supported `QT_QPA_PLATFORMTHEME=qt5ct:qt6ct` fallback syntax for the Hyprland session.
- Waybar now has an audio status module and a Fuzzel two-stage device picker. It enumerates current PipeWire/WirePlumber sinks and sources with `wpctl list audio sinks/sources`, validates a selected ID against the live list, calls `wpctl set-default`, and verifies the new default. It does not restart PipeWire/WirePlumber or change defaults during installation.
- Waybar receives paired `style-light.css` and `style-dark.css` files. It chooses based on the XDG portal appearance preference and watches stylesheet changes. The deployer reloads Waybar's own configuration after installing the new module; no audio service is restarted.
- The unified installer includes a plan-only deployment preview and deploys the Customization menu entry and Waybar files as the final user-level stage. Existing regular Waybar files and the desktop entry are preserved as timestamped backups.
- Official Arch base packages added for this layer: `gsettings-desktop-schemas`, `qt5ct` and `qt6ct`. No AUR or third-party repository is used.

The first test layer covers PipeWire list parsing, stale-device rejection, default selection verification, appearance persistence, portal value parsing, rollback on partial theme failure, Qt configuration preservation, protected-path refusal and user-local deployment backups. **These tests have not yet been run on the post-reinstall physical workstation.** The current self-hosted runner must be restored before Physical CI can provide a result.

Limitations remain intentional: applications need to support the portal/toolkit integration, Qt applications generally need a restart, Qt Quick/custom-rendered applications may ignore QPalette, and the selector changes default devices for new routing decisions rather than forcibly moving every already-running stream.

## Technical references

- [XDG Desktop Portal — Settings interface](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.Settings.html)
- [GTK 4 — gtk-interface-color-scheme](https://docs.gtk.org/gtk4/property.Settings.gtk-interface-color-scheme.html)
- [Electron — nativeTheme](https://www.electronjs.org/docs/latest/api/native-theme)
- [Qt — Platform Abstraction](https://doc.qt.io/qt-6/qpa.html)
- [Qt 6 — qt6ct configuration tool](https://github.com/trialuser02/qt6ct)

These interfaces provide mechanisms, not a guarantee that every third-party app uses them. Compatibility must be tested against the actual fixed application set and current versions.
