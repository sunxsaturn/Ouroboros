# M4 Control Center and System Manager — Alpha.67

## Scope

Alpha.62 introduces a native GTK4 Control Center and a read-only System
Manager status model. It is an observation interface, not a privileged
administration console.

The first UI exposes Overview, Desktop, Hardware, System Manager and Recovery
pages. It reports the operating system and kernel, Hyprland version, active
monitor modes, audio graph availability, NetworkManager/PipeWire/WirePlumber/
SDDM service states, an installed-package count, and restore-journal status.

## Runtime

The fixed workstation base manifest includes the official Arch packages
`gtk4` and `python-gobject`. Launch from the repository root as the normal
desktop user:

    python scripts/control_center/app.py

Safe command-line checks are also available without opening a window:

    python scripts/control_center/app.py --dry-run
    python scripts/control_center/app.py --check

The dry-run prints the launch plan without importing GTK or executing probes.
The check mode collects the read-only status model but does not open a window.

## Responsive layout and accessibility foundation — Alpha.64

The status cards use a GTK4 FlowBox with one or two columns according to
available content width. The navigation sidebar has its own bounded scrolling
area so longer page lists remain reachable without consuming the status
page's scroll position. The refresh control has a visible text label, and
status values can be selected for copying.

Refreshing rebuilds the read-only status cards while preserving the currently
selected page. The System Manager's read-only boundary notice is built through
one shared page-construction path so initial display and refreshed display stay
consistent.

The user confirmed in a live desktop session that cards rearrange when the
window is resized, refresh preserves the selected page, and all five
navigation pages remain accessible. This is limited live acceptance, not a
claim of full accessibility conformance. Keyboard-only navigation, high-
contrast/system-theme behavior, text scaling and assistive technology behavior still
require review.

## Keyboard navigation — Alpha.65

The Control Center registers fixed GTK application actions with standard
primary-modifier accelerators:

- `Ctrl+1` Overview
- `Ctrl+2` Desktop
- `Ctrl+3` Hardware
- `Ctrl+4` System Manager
- `Ctrl+5` Recovery
- `Ctrl+R` refresh status

The page shortcuts only select one of the five built-in read-only pages.
Refresh invokes the same bounded, read-only snapshot path as the visible
button. No command, target, package or operation can be supplied through a
shortcut. The visible header hint and refresh tooltip disclose the shortcuts.
Automated tests verify the exact action/accelerator registry, page routing and
refresh callback.

## User-local application-menu deployment — Alpha.63

The installer deploys the Control Center for the current desktop user after the
journaled system installation succeeds. It does not run as root and does not
require a terminal to launch afterward.

The deployment copies only the fixed application modules and the read-only
backup-status helper into:

    ~/.local/lib/arch-hyprland-desktop/control-center/

Each content version is stored in a versioned release directory. A
user-owned `current` symlink is atomically switched to the new release, and
the application-menu entry is written to:

    ~/.local/share/applications/org.archhyprland.ControlCenter.desktop

The launcher uses the user's Python interpreter and starts the GTK4 app
directly; it does not invoke a shell, sudo, pkexec or a system service. The
bundled helper remains adjacent to the deployed application so the Recovery
page continues to use the existing bounded, read-only restore-status probe.
The repository checkout may be moved or removed after deployment.

Deployment refuses root, missing/non-regular source files, symlinked install
path components, unexpected existing release pointers and a symlinked desktop
entry. It stages each immutable release before publishing the pointer and
writes the menu entry through a same-directory temporary file and atomic
replacement. Older content-addressed releases are retained; no user data,
Hyprland configuration, packages, services, disks or `/mnt/storage` contents
are modified by this deployment step.

The installer dry-run only reports this planned deployment. It does not create
directories, files, symlinks or application-menu entries. The deployment is
performed only after the user confirms `bash install.sh --apply` and the
journaled system transaction has completed successfully.

## Security boundary

- The application refuses to run as root.
- Every external command comes from an immutable, fixed probe registry.
- No user-supplied executable, argument vector, shell string or environment
  override is accepted.
- Commands use `shell=False`, no stdin, a bounded timeout, bounded captured
  output and a minimal environment.
- The UI does not use sudo, pkexec, a D-Bus system service or a privileged
  helper.
- No package transaction, update, service mutation, mount, disk, boot,
  wallpaper or configuration write operation is available.
- Package inventory is reduced to a count; package names and versions are not
  displayed.
- Restore-journal state is summarized without displaying private paths.
- Status output stays in process memory and is not saved or transmitted.
- The visual palette uses dark navy, blue, white, restrained red and green;
  yellow, orange and brown are excluded.

This first increment intentionally contains no administrative action buttons.
Privilege-mediated actions require a separate design review: a fixed
operation allowlist, explicit authorization, input validation, transaction
record, failure handling and recovery tests. Package and system changes cannot
be represented as automatically reversible.

## Validation

The standard-library test suite verifies the fixed command registry, rejection
of user-supplied commands, no-shell execution, bounded time/output, root
refusal, monitor parsing, private journal-path suppression, GTK-free dry-run,
and the absence of privileged actions. CI tests the backend without requiring
a graphical session.

M4 remains in progress at Alpha.67. The live application-menu deployment and
launch are confirmed on the user's Arch workstation. The responsive layout,
selected-page retention after refresh and five-page navigation have also
passed live review. Keyboard-only navigation, high-contrast/system-theme,
text-scaling and assistive technology review remain open. Privilege-boundary review
and recovery integration remain separate acceptance gates.

## Live-host CLI acceptance — 2026-11-30

On the active Arch workstation, both CLI modes passed:

- `--dry-run` confirmed the launch plan without importing GTK or running probes.
- `--check` collected **12 read-only status items** successfully and reported
  that no state-changing operation is available.

This verifies the status backend against the live host. Earlier Alpha.62/63
physical session checks confirmed the GUI opens and exposes all five pages;
Alpha.63 confirmed application-menu launch. Alpha.64 responsive layout,
refresh behavior and navigation were subsequently confirmed in the live
desktop session.

## Physical CI — passed

Physical CI run #255 passed on the stacked M4 branch. The workflow completed
manifest validation, all 195 tests, the complete application-set preflight,
shell syntax checks, project-update journal CLI checks in a disposable home,
and installer dry-runs without privileges.

## Alpha.64 automated coverage

Regression tests exercise responsive one-to-two-column FlowBox constraints,
non-selectable cards, and preservation of the selected navigation page during
refresh. The UI remains read-only; no package, service, disk, mount or privileged
operation was added.


## Alpha.65 automated coverage

Dedicated tests verify the fixed keyboard action and accelerator set, switching
to the correct page, use of the existing refresh path, and safe behavior when
the window or target page is unavailable. Keyboard shortcuts remain limited
to navigation and read-only refresh.


## Alpha.65 physical validation

Physical CI run #258 passed on the user's self-hosted Arch workstation.
All 199 automated tests passed, including the four keyboard-action tests.
Manifest validation, the complete 15-application preflight, shell syntax,
project-update journal checks, Control Center deployment dry-run and all
installer dry-runs completed successfully. No system changes were applied.


## Alpha.65 live keyboard acceptance — 2026-11-30

The user deployed the Alpha.65 application-menu update on the Arch workstation
and confirmed that all six shortcuts work: Ctrl+1 through Ctrl+5 navigate to
the five corresponding pages, and Ctrl+R refreshes status. This completes the
Alpha.65 live interaction acceptance. It does not constitute a assistive technology,
high-contrast, or text-scaling review.


## Visible keyboard focus — Alpha.66

Keyboard focus now has a persistent visual indicator on the two interactive
navigation surfaces: the page-navigation rows and the Refresh status button.
The indicator uses a two-pixel border with a high-contrast light-blue accent;
a transparent border is reserved in the unfocused state to avoid a layout
shift when focus moves. The refresh button is explicitly marked focusable.
Automated tests check both focus selectors, the visible border treatment and
the button focusability.

This is a focused keyboard-visibility improvement, not a full accessibility
claim. Screen-reader semantics, text scaling, system-theme/high-contrast
behavior and live keyboard focus appearance still require separate review.


## Alpha.66 physical validation

Physical CI run #264 passed on the self-hosted Arch workstation. All 203
automated tests passed, including the four visible-focus regression tests.
Manifest validation, the full application preflight, shell syntax,
project-update journal checks, deployment dry-run and installer dry-runs all
passed. No system changes were applied.


## Alpha.66 live focus-indicator acceptance — 2026-11-30

The user deployed Alpha.66 on the Arch workstation and confirmed that the
light-blue focus border is visible when moving through the Control Center with
Tab and Shift+Tab. The user also confirmed the visual result is satisfactory.
This confirms the tested navigation and Refresh focus indicator only; it does
not establish assistive technology, high-contrast/system-theme or text-scaling
conformance.


## Adaptive theme and typography — Alpha.67

All Control Center text styles now use relative `em` sizes instead of fixed
pixel font sizes. GTK resolves `em` against the inherited font size, allowing
the interface typography to follow the user's configured GTK font sizing.

On GTK 4.20 and newer, the stylesheet also follows the system color-scheme and
contrast preferences:

- Dark mode retains the established navy/blue appearance.
- Light mode uses pale neutral surfaces, dark readable text and blue controls.
- Higher-contrast mode strengthens card and navigation borders and increases
  the focus indicator from two to four pixels.
- A combined light/high-contrast rule keeps the text and borders dark against
  light surfaces.

The preference media queries are only loaded when the running GTK version is
4.20 or newer. On supported versions, the app explicitly reads GTK's
system-wide `gtk-interface-color-scheme` and `gtk-interface-contrast` settings
and forwards them to its CSS provider. It listens for both settings to change,
so the app updates while open. When the desktop reports an unsupported or
unspecified color scheme, the provider is explicitly kept in dark mode; a
light palette is never selected merely because the system preference is
unavailable. Older GTK 4 releases retain the default dark palette and relative
typography; unsupported media-query syntax and settings properties are not
used on those older parsers.

Automated tests cover the GTK version gate, scalable font declarations,
default dark appearance, light palette and both high-contrast variants. The
implementation follows GTK's documented relative `em` font sizing and its
GTK 4.20 color-scheme/contrast media-query support:

- https://docs.gtk.org/gtk4/css-properties.html
- https://docs.gtk.org/gtk4/css-overview.html
- https://docs.gtk.org/gtk4/property.CssProvider.prefers-contrast.html

Live light-mode and high-contrast appearance still require confirmation on the
workstation. The existing dark-mode visual acceptance remains unchanged.


## Alpha.67 physical validation

Physical CI run #284 passed on the self-hosted Arch workstation. All 218
automated tests passed, including the GTK-version gate, relative typography,
light palette, high-contrast styles, installed GTK CSS-provider parsing and
preference-bridge tests. Manifest validation, the
complete 15-application preflight, shell syntax, update-journal checks,
Control Center deployment dry-run and all installer dry-runs passed. No system
changes were applied.


The installed GTK runtime accepted the version-gated stylesheet without CSS
parsing errors. The app uses `load_from_string` when available, with a
compatibility fallback to `load_from_data` for older GTK 4 builds; the final
physical run completed without the earlier deprecation warning.


## System preference bridge — Alpha.67 correction

The first Alpha.67 integration loaded the CSS media-query rules but did not
forward the desktop's GTK settings to the per-application CSS provider. This
was corrected before live theme acceptance. The Control Center now initializes
the provider to the established dark palette and normal contrast, reads the
system color-scheme/contrast values on GTK 4.20+, then updates those provider
properties whenever GTK settings emit their corresponding change notifications.
Unsupported or unspecified settings preserve dark mode and normal contrast.

Regression tests cover dark fallback, light preference, increased contrast,
live preference changes and the GTK version boundary. The live GTK CI test is
also extended to exercise the actual typed CSS-provider properties.


## Temporary light-theme preview — Alpha.67

The Control Center can be launched with `--preview-light` to inspect its light
palette without changing system settings:

    python scripts/control_center/app.py --preview-light

This override is scoped to the Control Center's CSS provider for that process.
It does not write GTK settings, desktop portals, configuration files or
persistent environment variables. Close the preview window to return to the
normal system-preference behavior. The option requires GTK 4.20 or newer and
fails closed on older GTK versions.

The system-preference bridge itself remains separate: normal launch reads
GTK's system color-scheme/contrast settings and tracks subsequent changes.
The preview flag is a visual QA aid, not a replacement for that integration.


## System-preference bridge and preview validation

The CSS provider is initialized to dark mode and normal contrast, then updated
from GTK's system-wide `gtk-interface-color-scheme` and
`gtk-interface-contrast` settings on GTK 4.20+. The app tracks setting-change
notifications. Unspecified or unsupported system preferences preserve the
dark palette. The optional `--preview-light` switch overrides only this
application's CSS provider, disables preference-following for that preview
process and does not write GTK or desktop settings.


## Final Alpha.67 physical acceptance — run #284

Run #284 validated the final GTK preference bridge, isolated preview option,
and modern stylesheet-loading helper. All 218 tests passed; manifest
validation, the fixed 15-application preflight, shell syntax, update-journal
CLI, Control Center deployment dry-run and installer dry-runs also passed.
No system configuration or package state was changed.


## System-adaptive light/dark mode on Hyprland — Alpha.67

The Control Center follows GTK's system color-scheme preference; it does not
keep a separate theme toggle or write desktop appearance settings.

On Wayland, GTK obtains desktop-wide settings through the XDG Settings portal.
The fixed Arch base manifest therefore includes all three required packages:
`xdg-desktop-portal`, `xdg-desktop-portal-gtk` and
`xdg-desktop-portal-hyprland`. Hyprland's shipped portal preference routes
requests through its compositor backend and falls back to GTK; GTK provides
the Settings interface used for system appearance.

On GTK 4.20 and newer, the Control Center reads
`gtk-interface-color-scheme`, maps the light/dark preference to its local CSS
provider, and follows subsequent setting-change notifications while open.
When the system reports no supported preference, the established dark palette
is retained. The application does not call `gsettings set`, change portal
configuration, or write any desktop setting.

A user-level portal override or a missing/unavailable Settings backend can
prevent the preference from reaching GTK; in that case the app deliberately
keeps its dark fallback rather than guessing the system theme.

References:
- GTK Settings on Wayland: https://docs.gtk.org/gtk4/class.Settings.html
- GTK system color-scheme property: https://docs.gtk.org/gtk4/property.Settings.gtk-interface-color-scheme.html
- XDG Settings portal appearance key: https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.Settings.html
- Hyprland's default portal routing: https://github.com/hyprwm/Hyprland/blob/main/assets/hyprland-portals.conf
