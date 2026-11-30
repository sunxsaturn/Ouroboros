# Control Center assistive-technology support

The Control Center uses standard GTK4 widgets, which expose their built-in
accessible roles and text to assistive technologies. This increment adds
specific metadata for the Refresh action and non-interrupting status updates.

## Refresh action

The Refresh status button exposes `Control+R` through GTK's accessible
keyboard-shortcuts property. Its visible label and tooltip remain available.

## Refresh announcements

On GTK 4.14 and newer, a completed refresh requests a medium-priority screen
reader announcement with the number of status items updated. A failed refresh
requests a medium-priority message that the displayed status may be out of
date. Medium priority lets the announcement wait for a suitable pause rather
than interrupting current speech.

On GTK versions before 4.14, the announcement helper safely does nothing;
normal visual status refresh behavior is unchanged. If the Python GTK binding
does not expose the optional accessible-property interface, shortcut metadata
is skipped without affecting the button or its keyboard accelerator.

## Validation boundary

Automated tests exercise accessible-property forwarding, announcement priority,
and the GTK version fallback. These tests do not prove that Orca or another
assistive technology speaks the messages on every desktop, nor do they
establish full screen-reader conformance. A live assistive-technology review
is still required.
