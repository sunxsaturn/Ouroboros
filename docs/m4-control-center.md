# M4 Control Center and System Manager — Alpha.60 foundation

## Scope

Alpha.60 starts M4 with a native GTK4 Control Center and a read-only System
Manager status model. It is deliberately an observation interface, not a
privileged administration console.

The first UI exposes Overview, Desktop, Hardware, System Manager and Recovery
pages. It reports the OS and kernel, Hyprland version, active monitor modes,
audio graph availability, NetworkManager/PipeWire/WirePlumber/SDDM service
states, an installed-package count, and restore-journal status.

## Runtime

The official Arch packages in the base manifest (gtk4 and python-gobject) are
required. Launch from the repository root:

    python scripts/control_center/app.py

Safe checks are also available without opening a window:

    python scripts/control_center/app.py --dry-run
    python scripts/control_center/app.py --check

The dry-run prints the launch plan without importing GTK or executing probes.
The check mode collects the read-only status model but does not open a window.

## Security boundary

- The application refuses to run as root.
- All subprocesses are selected from an immutable, fixed probe registry.
- No user-supplied executable, argument vector, shell string or environment
  override is accepted.
- Commands run with shell=False, no stdin, a bounded timeout and bounded
  captured output.
- The UI does not use sudo, pkexec, a D-Bus system service, or a privileged
  helper.
- No package transaction, update, service mutation, mount, disk, boot,
  wallpaper or configuration write operation is available.
- Package inventory is reduced to a count; package names and versions are not
  displayed by the Control Center.
- Restore-journal state is summarized without displaying private paths.
- Status output stays in process memory and is not saved or transmitted.

This first increment intentionally contains no administrative action buttons.
Privilege-mediated actions will be added only after each operation has an
explicit allowlist, authorization prompt, input validation, transaction record,
failure handling, and recovery test. Package/system changes cannot be
represented as automatically reversible.

## Validation

The standard-library test suite verifies the fixed command registry, rejection
of user-supplied commands, no-shell execution, bounded time/output, root
refusal, monitor parsing, private journal-path suppression, and a GTK-free
dry-run path. CI tests the backend without requiring a graphical session.

This is a first M4 foundation, not a completed Control Center or System Manager.
