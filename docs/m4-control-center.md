# Arch Hyprland Control Center — Alpha.68

## Scope

The Control Center is a native GTK4, unprivileged, read-only status application. It is an observation interface, not a privileged administration console.

It contains five fixed pages:

- **Overview:** operating system, kernel and installed-package count.
- **Desktop:** Hyprland version and active displays.
- **Hardware:** audio-graph availability.
- **System Manager:** NetworkManager, PipeWire, WirePlumber and SDDM state, plus an explicit read-only boundary notice.
- **Recovery:** read-only restore-journal status.

The UI has no package, service, mount, disk, boot, wallpaper or configuration mutation. It refuses root execution. External commands come only from a fixed probe registry and run without a shell, with bounded timeouts/output and a minimal environment.

## Normal launch and deployment

The unified installer deploys the application for the current desktop user after the journaled installer transaction succeeds. The deployer stores content-addressed releases under:

    ~/.local/lib/arch-hyprland-desktop/control-center/

It atomically switches a user-owned `current` symlink and publishes:

    ~/.local/share/applications/org.archhyprland.ControlCenter.desktop

The application-menu entry starts the user's Python interpreter directly. It does not invoke a shell, sudo, pkexec or a system service. The deployed bundle includes the read-only restore-status helper.

Run from a repository checkout as the normal desktop user:

    python scripts/control_center/app.py

Safe CLI checks:

    python scripts/control_center/app.py --dry-run
    python scripts/control_center/app.py --check

The dry-run prints the launch plan without importing GTK or executing probes. The check mode collects the read-only status model without opening a window. Deployment dry-run:

    python scripts/install/deploy-control-center.py --dry-run

The deployment is user-local and does not change packages, services, Hyprland configuration, disks, mounts or `/mnt/storage`.

## Layout and keyboard navigation

Status cards use a GTK FlowBox that adapts between one and two columns. The navigation sidebar has bounded independent scrolling. Refresh rebuilds status cards while preserving the currently selected page. Status values are selectable for copying.

Keyboard shortcuts are fixed:

- `Ctrl+1` — Overview
- `Ctrl+2` — Desktop
- `Ctrl+3` — Hardware
- `Ctrl+4` — System Manager
- `Ctrl+5` — Recovery
- `Ctrl+R` — refresh status

Navigation and Refresh have a visible keyboard-focus border. The user confirmed the five page shortcuts, refresh shortcut and visible focus indicator on the physical Arch workstation.

## Automatic system appearance

The normal application follows the desktop's GTK system color-scheme preference. It does not expose a manual theme selector and does not write GSettings, portal or desktop configuration.

On GTK 4.20 and newer, the Control Center reads GTK's `gtk-interface-color-scheme` and `gtk-interface-contrast` settings, forwards the values to its local CSS provider and listens for changes while the application is open. Dark remains the safe fallback when the preference is unavailable or unsupported. Relative `em` font sizes follow the inherited GTK font size.

On Wayland, GTK obtains desktop settings through the XDG Settings portal. The fixed Arch base manifest includes:

- `xdg-desktop-portal`
- `xdg-desktop-portal-gtk`
- `xdg-desktop-portal-hyprland`

The Control Center loads the color-scheme/contrast media-query stylesheet only on GTK 4.20+, avoiding unsupported CSS properties on older GTK 4 releases. A user-level portal override or unavailable Settings backend can prevent the preference from reaching GTK; in that case the application retains its dark fallback rather than guessing.

### Optional visual previews

These process-local preview flags inspect the palette without changing desktop settings:

| Command | Preview |
|---|---|
| `python scripts/control_center/app.py --preview-light` | Light palette, normal contrast |
| `python scripts/control_center/app.py --preview-high-contrast` | Dark palette, increased contrast |
| `python scripts/control_center/app.py --preview-light-high-contrast` | Light palette, increased contrast |

Close the preview window to end the override. A normal launch resumes following the system preference. The user has accepted the light palette and both high-contrast combinations.

## Read-only and privacy boundary

- The application refuses root execution.
- Every external command comes from a fixed probe registry.
- No user-supplied executable, argument vector, shell string or environment override is accepted.
- Commands use `shell=False`, no stdin, bounded timeouts, bounded output and a minimal environment.
- No sudo, pkexec, D-Bus privileged broker or privileged helper is present.
- Package inventory is reduced to a count; package names and versions are not displayed.
- Restore-journal state is summarized without displaying private paths.
- Status output stays in process memory and is not saved or transmitted.
- The protected `/mnt/storage` path is not accessed.

## Live workstation acceptance

The user confirmed on the physical Arch workstation:

- The application opens from the Hyprland application menu.
- All five pages are available and responsive.
- Refresh preserves the selected page.
- `Ctrl+1` through `Ctrl+5` and `Ctrl+R` work.
- The light-blue keyboard focus border is visible and accepted.
- Light mode is accepted.
- Dark/high-contrast and light/high-contrast previews are both accepted.

## Automated and physical validation

- Alpha.64 Physical CI #255 passed.
- Alpha.65 Physical CI #258 passed.
- Alpha.66 Physical CI #264 passed.
- Alpha.67 Physical CI #287 passed.
- Alpha.68 Physical CI #288 passed with all 221 tests and complete application preflight/dry-runs.
- Integrated Alpha.66–68 Physical CI #292 passed.
- Clean-base Alpha.64–68 Physical CI #294 passed with 221 tests.
- Full M4 integration Physical CI #295 passed with 221 tests, manifest validation, complete 15-application preflight, shell syntax, update-journal CLI, Control Center deployment dry-run and installer dry-runs.
- Portal dependency regression Physical CI #296 passed after adding coverage for the three Wayland appearance portal packages.

Screen-reader functionality is not a project requirement and is out of scope. The Control Center remains read-only; any future privileged-action design would require separate threat modeling, authorization boundaries, transaction semantics and recovery tests.
