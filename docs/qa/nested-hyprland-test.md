# Nested Hyprland Acceptance Test

## Purpose

Validate a second Hyprland compositor as a window inside the already-running Wayland desktop. This is a bare-metal test and does not require a VM, TTY switch, logout, reboot, or display-manager change.

## Safety model

- The test requires an active parent Hyprland session and verifies its IPC endpoint before launch.
- The nested compositor receives a private temporary XDG_RUNTIME_DIR, XDG_CONFIG_HOME, XDG_CACHE_HOME, and XDG_STATE_HOME.
- Its configuration is generated in that temporary directory; the user's existing Hyprland configuration is neither sourced nor overwritten.
- The nested process inherits the parent Wayland socket as an absolute client connection path, but creates its own compositor runtime state.
- Systemd/D-Bus session environment integration is disabled for the nested process.
- Cleanup signals only the exact nested child PID started by this script. It never uses pkill, killall, systemctl, or parent-session dispatch.
- The parent Hyprland IPC endpoint is checked again after the nested compositor exits.
- No disk, boot, service, mount, or /mnt/storage operation is performed.

## Run

From a terminal inside the working Hyprland desktop:

```bash
bash scripts/host/test-nested-hyprland.sh --dry-run
bash scripts/host/test-nested-hyprland.sh
```

The second command opens a nested Hyprland window. In that window, use Kitty to type, open a second terminal with SUPER+ENTER, and test pointer movement, focus, and window manipulation. Close only the nested compositor with SUPER+SHIFT+Q.

## Acceptance evidence

The script can verify that the nested process starts and exits and that the parent compositor responds before and after. A human must still confirm visible rendering, keyboard input, pointer input, and window management in the nested window. Record those observations separately; a process-level pass alone is not full nested-desktop acceptance.

## Failure handling

If nested startup fails, the script prints the nested log tail and removes its temporary files. The parent session is not signalled. If the terminal is interrupted, cleanup sends SIGTERM only to the nested process PID created by this test. Do not close the parent session to recover from a nested test failure.
