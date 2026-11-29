#!/usr/bin/env bash
# Launch a second Hyprland compositor as a Wayland window inside the current session.
# All nested runtime/config/cache/state files live in a private temporary directory.
# The parent compositor is queried before and after; it is never signalled or reconfigured.
set -Eeuo pipefail

usage() {
    cat <<'EOF'
Usage: bash scripts/host/test-nested-hyprland.sh [--dry-run|--help]

Default: launch a nested Hyprland window inside the current Wayland session.
Close the nested session with SUPER+SHIFT+Q. The parent desktop stays running.
--dry-run: print the safety plan without launching a compositor.
EOF
}

MODE="${1:---run}"
if (( $# > 1 )) || [[ "$MODE" != "--run" && "$MODE" != "--dry-run" && "$MODE" != "--help" ]]; then
    usage >&2
    exit 2
fi
if [[ "$MODE" == "--help" ]]; then usage; exit 0; fi

if [[ "$MODE" == "--dry-run" ]]; then
    cat <<'EOF'
PLAN ONLY — no compositor, config, service, disk, or system setting will be changed.
The test will:
  1. Verify the current Hyprland parent and its Wayland socket.
  2. Create a private temporary runtime/config/cache/state directory.
  3. Launch a second Hyprland process using the parent Wayland socket.
  4. Open Kitty in the nested window for keyboard, pointer and window-management checks.
  5. Exit only the nested compositor, then verify the parent is still responsive.
No reboot, logout, service change, disk operation, or /mnt/storage access is involved.
EOF
    exit 0
fi

for command_name in Hyprland hyprctl kitty realpath mktemp; do
    if ! command -v "$command_name" >/dev/null 2>&1; then
        echo "Missing required command: $command_name" >&2
        exit 3
    fi
done

: "${XDG_RUNTIME_DIR:?Run this from the active Wayland desktop (XDG_RUNTIME_DIR is missing).}"
: "${WAYLAND_DISPLAY:?Run this from the active Wayland desktop (WAYLAND_DISPLAY is missing).}"
: "${HYPRLAND_INSTANCE_SIGNATURE:?The active parent Hyprland instance could not be identified.}"
PARENT_RUNTIME="$(realpath -e -- "$XDG_RUNTIME_DIR")"
if [[ "$WAYLAND_DISPLAY" = /* ]]; then
    PARENT_SOCKET="$WAYLAND_DISPLAY"
else
    PARENT_SOCKET="$PARENT_RUNTIME/$WAYLAND_DISPLAY"
fi
if [[ ! -S "$PARENT_SOCKET" ]]; then
    echo "Parent Wayland socket is unavailable: $PARENT_SOCKET" >&2
    exit 4
fi

PARENT_SIGNATURE="$HYPRLAND_INSTANCE_SIGNATURE"
parent_check() {
    XDG_RUNTIME_DIR="$PARENT_RUNTIME" \
    WAYLAND_DISPLAY="$WAYLAND_DISPLAY" \
    HYPRLAND_INSTANCE_SIGNATURE="$PARENT_SIGNATURE" \
        hyprctl -j version >/dev/null
}
if ! parent_check; then
    echo "Parent Hyprland did not respond before the test; refusing to launch." >&2
    exit 4
fi

TMP_BASE="$(realpath -e -- /tmp)"
case "$TMP_BASE" in
    /mnt/storage|/mnt/storage/*)
        echo "Refusing: /tmp resolves inside protected /mnt/storage." >&2
        exit 4
        ;;
esac
WORK="$(mktemp -d "$TMP_BASE/arch-hyprland-nested.XXXXXX")"
chmod 700 "$WORK"
mkdir -p "$WORK/runtime" "$WORK/config" "$WORK/cache" "$WORK/state"
chmod 700 "$WORK/runtime"

cat > "$WORK/hyprland.lua" <<'LUA'
-- Isolated test configuration. It does not read or source the user's desktop config.
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = "auto" })
hl.config({
    general = { gaps_in = 4, gaps_out = 8, border_size = 2, layout = "dwindle" },
    decoration = { rounding = 6 },
    misc = { disable_hyprland_logo = true, disable_splash_rendering = true },
})
hl.bind("SUPER + RETURN", hl.dsp.exec_cmd("kitty --title 'Nested Hyprland Test'"))
hl.bind("SUPER + SHIFT + Q", hl.dsp.exec_cmd("hyprctl dispatch exit"))
hl.on("hyprland.start", function()
    hl.exec_cmd("kitty --title 'Nested Hyprland Test'")
end)
LUA

LOG="$WORK/nested-hyprland.log"
NESTED_PID=""
cleanup() {
    if [[ -n "$NESTED_PID" ]] && kill -0 "$NESTED_PID" 2>/dev/null; then
        kill -TERM "$NESTED_PID" 2>/dev/null || true
        wait "$NESTED_PID" 2>/dev/null || true
    fi
    if [[ -n "$WORK" && -d "$WORK" ]]; then
        rm -rf -- "$WORK"
    fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

echo "Launching isolated nested Hyprland. Parent signature: $PARENT_SIGNATURE"
echo "Temporary test log: $LOG"
env \
    -u HYPRLAND_INSTANCE_SIGNATURE \
    -u HYPRLAND_CMD \
    -u XDG_CURRENT_DESKTOP \
    -u XDG_SESSION_DESKTOP \
    XDG_RUNTIME_DIR="$WORK/runtime" \
    XDG_CONFIG_HOME="$WORK/config" \
    XDG_CACHE_HOME="$WORK/cache" \
    XDG_STATE_HOME="$WORK/state" \
    WAYLAND_DISPLAY="$PARENT_SOCKET" \
    HYPRLAND_NO_SD_VARS=1 \
    HYPRLAND_NO_SD_TARGET=1 \
    HYPRLAND_NO_SD_NOTIFY=1 \
    Hyprland --config "$WORK/hyprland.lua" >"$LOG" 2>&1 &
NESTED_PID=$!

READY=0
for _ in {1..20}; do
    if ! kill -0 "$NESTED_PID" 2>/dev/null; then
        break
    fi
    if grep -Eqi 'Running on WAYLAND_DISPLAY|wayland backend|Instance Signature' "$LOG" 2>/dev/null; then
        READY=1
        break
    fi
    sleep 1
done

if ! kill -0 "$NESTED_PID" 2>/dev/null; then
    echo "Nested Hyprland exited during startup. Diagnostic tail:" >&2
    tail -n 60 "$LOG" >&2 || true
    exit 5
fi
if (( READY == 0 )); then
    echo "Nested process is still running, but readiness was not confirmed from its log." >&2
    echo "Diagnostic tail:" >&2
    tail -n 40 "$LOG" >&2 || true
    exit 5
fi

cat <<'EOF'
Nested compositor is running.
Inside the nested window:
  - Type in Kitty to check keyboard input.
  - Open another terminal with SUPER+ENTER.
  - Move/focus/resize windows with the mouse and configured compositor controls.
  - Close the nested session with SUPER+SHIFT+Q.

Do not log out or reboot. Return here after closing the nested window.
EOF

set +e
wait "$NESTED_PID"
NESTED_STATUS=$?
set -e
NESTED_PID=""

if ! parent_check; then
    echo "FAIL: the parent Hyprland did not respond after nested exit." >&2
    tail -n 60 "$LOG" >&2 || true
    exit 6
fi

echo "PASS: nested process exited (status $NESTED_STATUS); parent Hyprland remains responsive."
echo "This verifies process/session isolation, not yet a human-confirmed keyboard/mouse acceptance."
