#!/usr/bin/env python3
"""Reliable Ouroboros Hyprland session bootstrap with visible diagnostics."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from datetime import datetime
from typing import Callable, Sequence

SCRIPTS_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(SCRIPTS_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_ROOT))

from settings import appearance  # noqa: E402
from wallpaper import engine  # noqa: E402
import brand_cursor  # noqa: E402

RUNNER = Callable[..., subprocess.CompletedProcess]
LAUNCHER = Callable[..., object]


def _run_optional(command: Sequence[str], runner: RUNNER, timeout: int = 12) -> bool:
    try:
        result = runner(
            list(command), stdin=subprocess.DEVNULL, capture_output=True,
            text=True, timeout=timeout, check=False, shell=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def _log(home: Path, lines: Sequence[str]) -> None:
    """Append bounded, user-local startup diagnostics; never follow symlinked paths."""
    try:
        state = home / ".local" / "state" / "ouroboros"
        for parent in (home / ".local", home / ".local" / "state", state):
            if parent.is_symlink():
                return
        if state.resolve(strict=False) != state:
            return
        state.mkdir(parents=True, exist_ok=True, mode=0o700)
        log_path = state / "session-startup.log"
        if log_path.is_symlink():
            return
        with log_path.open("a", encoding="utf-8") as stream:
            stream.write(f"\n[{datetime.now().astimezone().isoformat(timespec='seconds')}] session start\n")
            for line in lines:
                stream.write(f"{line}\n")
        log_path.chmod(0o600)
    except OSError:
        pass


def _wait_for_image_folder(
    candidates: Sequence[Path], *, wait_seconds: float,
    sleep: Callable[[float], None], monotonic: Callable[[], float],
) -> Path | None:
    deadline = monotonic() + max(0.0, wait_seconds)
    while True:
        for candidate in candidates:
            try:
                if engine.scan_folder(candidate):
                    return engine.validate_folder(candidate)
            except (OSError, engine.WallpaperError):
                continue
        remaining = deadline - monotonic()
        if remaining <= 0:
            return None
        sleep(min(0.5, remaining))


def _prepare_wallpaper(
    home: Path, *, directories: Sequence[Path] | None, wait_seconds: float,
    sleep: Callable[[float], None], monotonic: Callable[[], float],
) -> str:
    raw = engine._read(engine.preferences_path(home))
    candidates = list(directories) if directories is not None else engine.default_wallpaper_directories(home)

    if raw is None:
        folder = _wait_for_image_folder(
            candidates, wait_seconds=wait_seconds, sleep=sleep, monotonic=monotonic,
        )
        if folder is None:
            return "No mounted local wallpaper folder was ready; no wallpaper preferences were created."
        if engine.initialize_default_library(home=home, directories=[folder]):
            return f"Activated {folder} with random one-minute rotation."
        return "The default wallpaper library was not changed because saved preferences took priority."

    try:
        saved = json.loads(raw.decode("utf-8"))
        if not isinstance(saved, dict):
            raise ValueError("preferences are not an object")
        saved_folder = str(saved.get("folder", ""))
        recover_paused_rotation = str(saved.get("last_error", "")).startswith("Rotation paused:")
    except (UnicodeError, json.JSONDecodeError, ValueError):
        return "Saved wallpaper preferences are unreadable; the original file was preserved."

    if saved_folder:
        saved_path = Path(saved_folder)
        ready = _wait_for_image_folder(
            [saved_path], wait_seconds=wait_seconds, sleep=sleep, monotonic=monotonic,
        )
        if ready is None:
            # Only migrate a missing path that Ouroboros itself recognizes as a
            # default library location. A user-chosen custom path is never replaced.
            known = {
                Path(path).resolve(strict=False)
                for path in engine.default_wallpaper_directories(home)
            }
            if saved_path.resolve(strict=False) in known:
                replacement = _wait_for_image_folder(
                    [path for path in candidates if Path(path).resolve(strict=False) != saved_path.resolve(strict=False)],
                    wait_seconds=wait_seconds, sleep=sleep, monotonic=monotonic,
                )
                if replacement is not None:
                    try:
                        preferences = engine.normalize(saved)
                        images = engine.scan_folder(replacement)
                        old_name = Path(preferences["current"]).name if preferences["current"] else ""
                        matching = next((image for image in images if image.name == old_name), None)
                        preferences["folder"] = str(replacement)
                        preferences["current"] = str(matching) if matching else ""
                        if not matching:
                            preferences["next_change"] = 0
                            preferences["history"] = []
                        engine.save_preferences(preferences, home)
                        if matching:
                            engine.restore_current(home=home, attempts=20, retry_delay=0.5)
                        if preferences["active"] or recover_paused_rotation:
                            engine.set_rotation_active(True, home)
                        return f"Recovered the saved wallpaper library at {replacement}; rotation settings were preserved."
                    except (OSError, ValueError, engine.WallpaperError) as exc:
                        return f"Wallpaper library recovery needs attention: {exc}"
            return "Saved wallpaper volume is not mounted; preferences were preserved without pausing or overwriting them."

    try:
        preferences = engine.load_preferences(home)
        if preferences["folder"] and preferences["current"]:
            restored = engine.restore_current(home=home, attempts=20, retry_delay=0.5)
            if restored:
                if preferences["active"] or recover_paused_rotation:
                    engine.set_rotation_active(True, home)
                return "Restored the saved wallpaper and preserved its rotation preference."
            if preferences["active"] or recover_paused_rotation:
                preferences["current"] = ""
                preferences["next_change"] = 0
                preferences["history"] = []
                engine.save_preferences(preferences, home)
                engine.set_rotation_active(True, home)
                return "The saved image was unavailable; a replacement was applied and rotation resumed."
            return "The saved wallpaper image is unavailable; the selected library remains paused."
        if preferences["folder"] and (
            preferences["active"]
            or recover_paused_rotation
            or (not preferences["current"] and not preferences["last_error"])
        ):
            # A previous first-login attempt may have saved the folder before
            # awww failed to apply its first image. Retry that incomplete setup.
            engine.set_rotation_active(True, home)
            return "Resumed or completed setup of the saved wallpaper library."
        return "No active wallpaper was selected; saved preferences were preserved."
    except (OSError, ValueError, engine.WallpaperError) as exc:
        return f"Wallpaper setup needs attention: {exc}"


def _launch(
    command: Sequence[str], *, which: Callable[[str], str | None], launcher: LAUNCHER,
) -> bool:
    executable = which(command[0])
    if not executable:
        return False
    try:
        launcher(
            [executable, *command[1:]], stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            close_fds=True, start_new_session=True, shell=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return True


def run_startup(
    *, home: Path | None = None, project_root: Path | None = None,
    runner: RUNNER = subprocess.run, launcher: LAUNCHER = subprocess.Popen,
    which: Callable[[str], str | None] = shutil.which,
    sleep: Callable[[float], None] = time.sleep,
    monotonic: Callable[[], float] = time.monotonic,
    wallpaper_directories: Sequence[Path] | None = None,
    wallpaper_wait_seconds: float = 60.0,
) -> dict[str, object]:
    """Prepare the session, supervise Waybar, then launch the configured apps."""
    current_home = (home or Path.home()).resolve(strict=True)
    root = project_root or PROJECT_ROOT
    reports: list[str] = []

    imported = [
        name for name in (
            "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "HYPRLAND_INSTANCE_SIGNATURE",
            "DBUS_SESSION_BUS_ADDRESS", "XDG_CURRENT_DESKTOP",
            "GDK_BACKEND", "SDL_VIDEO_DRIVER", "SDL_VIDEO_WAYLAND_MODE_EMULATION",
            "SDL_VIDEO_WAYLAND_SCALE_TO_DISPLAY", "QT_QPA_PLATFORMTHEME",
            "XCURSOR_THEME", "XCURSOR_SIZE", "XCURSOR_PATH",
            "HYPRCURSOR_THEME", "HYPRCURSOR_SIZE",
        ) if os.environ.get(name)
    ]
    if not os.environ.get("WAYLAND_DISPLAY") or not os.environ.get("XDG_RUNTIME_DIR"):
        reports.append("WARNING: Wayland session variables are missing; graphical launches may fail.")
    _run_optional(["systemctl", "--user", "daemon-reload"], runner)
    if imported and not _run_optional(["systemctl", "--user", "import-environment", *imported], runner):
        reports.append("WARNING: the graphical environment could not be imported into the user service manager.")
    if "DBUS_SESSION_BUS_ADDRESS" in imported and not _run_optional(
        ["dbus-update-activation-environment", "--systemd", *imported], runner
    ):
        reports.append("WARNING: toolkit and Wayland variables could not be imported into the D-Bus activation environment.")
    if not _run_optional(["systemctl", "--user", "start", "arch-hyprland-accent-portal.service"], runner):
        reports.append("WARNING: wallpaper accent portal could not be started.")

    try:
        reports.append(_prepare_wallpaper(
            current_home, directories=wallpaper_directories,
            wait_seconds=wallpaper_wait_seconds, sleep=sleep, monotonic=monotonic,
        ))
    except (OSError, ValueError, engine.WallpaperError, subprocess.SubprocessError) as exc:
        # Wallpaper is optional for a usable session. A daemon/SSD failure must
        # never prevent the panel, launcher or other session applications.
        reports.append(f"ERROR: wallpaper setup failed; continuing without changing the desktop startup: {exc}")

    # Reapply the single 30px theme after Hyprland and the user service manager
    # are ready. Palette rotations refresh it again through wallpaper/engine.py.
    if brand_cursor._has_live_cursor_manager():
        try:
            if brand_cursor._refresh_cursor_manager(runner):
                reports.append("Ouroboros broadsword cursor applied to the live Hyprland session.")
            else:
                reports.append("WARNING: the live Hyprland cursor manager was unavailable.")
        except (brand_cursor.CursorPaletteError, OSError, subprocess.SubprocessError) as exc:
            reports.append(f"WARNING: Ouroboros cursor refresh failed: {exc}")

    try:
        state = appearance.ensure_default_mode(root=root)
        if not state.get("changed", False):
            appearance.set_mode(str(state["mode"]), root=root)
        reports.append(f"Applied the saved {state['mode']} appearance profile.")
    except (OSError, ValueError, appearance.AppearanceError, KeyError) as exc:
        reports.append(f"ERROR: appearance setup failed: {exc}")

    # Start desktop-session units only after wallpaper and appearance have
    # completed, so the supervised panel never races its stylesheet/palette.
    if not _run_optional(["systemctl", "--user", "start", "graphical-session.target"], runner):
        reports.append("WARNING: graphical-session.target could not be started; direct application fallbacks remain available.")

    monitor_script = root / "scripts" / "settings" / "monitor_auto.py"
    if monitor_script.is_file():
        if not _run_optional([sys.executable, str(monitor_script)], runner, timeout=20):
            reports.append("WARNING: automatic monitor selection did not complete.")

    waybar_config = current_home / ".config" / "waybar" / "config.jsonc"
    waybar_style = current_home / ".config" / "waybar" / "style.css"
    waybar_started = False
    if waybar_config.is_file() and waybar_style.is_file():
        waybar_started = _run_optional(
            ["systemctl", "--user", "restart", "arch-hyprland-waybar.service"],
            runner, timeout=20,
        )
        if waybar_started:
            waybar_started = _run_optional(
                ["systemctl", "--user", "is-active", "--quiet", "arch-hyprland-waybar.service"],
                runner, timeout=8,
            )
        if waybar_started:
            reports.append("Waybar started under its supervised systemd user service.")
        else:
            # Stop a flapping unit before falling back to a directly supervised
            # process; otherwise a delayed systemd restart could create two bars.
            _run_optional(
                ["systemctl", "--user", "stop", "arch-hyprland-waybar.service"],
                runner, timeout=8,
            )
            waybar_started = _launch(
                ["waybar", "--config", str(waybar_config), "--style", str(waybar_style)],
                which=which, launcher=launcher,
            )
            reports.append(
                "WARNING: Waybar service failed; direct Waybar fallback was launched."
                if waybar_started else
                "ERROR: Waybar could not be started. Check the Waybar service journal."
            )
    else:
        reports.append("ERROR: Waybar config.jsonc or style.css is missing; its panel was not started.")

    for command in (
        ("easyeffects", "--service-mode", "--hide-window"),
        ("flatpak", "run", "com.discordapp.Discord"),
        ("steam", "-silent"),
        ("firefox",),
        ("spotify-launcher",),
    ):
        if _launch(command, which=which, launcher=launcher):
            reports.append(f"Autostarted {command[0]}.")
        else:
            reports.append(f"WARNING: {command[0]} is not installed or could not be launched.")

    _log(current_home, reports)
    return {"status": "started" if waybar_started else "partial", "reports": tuple(reports)}


def main() -> int:
    try:
        result = run_startup()
    except Exception as exc:
        home = Path.home()
        _log(home, [f"FATAL: session startup aborted: {type(exc).__name__}: {exc}"])
        print(f"Ouroboros session startup failed: {exc}", file=sys.stderr)
        return 1
    print("Ouroboros session initialization complete.")
    for report in result["reports"]:
        print(f"- {report}")
    print(f"Session log: {Path.home() / '.local/state/ouroboros/session-startup.log'}")
    return 0 if result["status"] == "started" else 1


if __name__ == "__main__":
    raise SystemExit(main())
