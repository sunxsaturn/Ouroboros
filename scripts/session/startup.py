#!/usr/bin/env python3
"""Apply Ouroboros desktop personalization in a deterministic Hyprland startup order."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from typing import Callable, Sequence

SCRIPTS_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(SCRIPTS_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_ROOT))

from settings import appearance  # noqa: E402
from wallpaper import engine  # noqa: E402


RUNNER = Callable[..., subprocess.CompletedProcess]
LAUNCHER = Callable[..., object]


def _run_optional(command: Sequence[str], runner: RUNNER, timeout: int = 12) -> bool:
    try:
        result = runner(
            list(command),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            shell=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def _wait_for_image_folder(
    candidates: Sequence[Path],
    *,
    wait_seconds: float,
    sleep: Callable[[float], None],
    monotonic: Callable[[], float],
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
    home: Path,
    *,
    directories: Sequence[Path] | None,
    wait_seconds: float,
    sleep: Callable[[float], None],
    monotonic: Callable[[], float],
) -> str:
    raw = engine._read(engine.preferences_path(home))
    if raw is None:
        candidates = list(directories) if directories is not None else engine.default_wallpaper_directories(home)
        folder = _wait_for_image_folder(
            candidates,
            wait_seconds=wait_seconds,
            sleep=sleep,
            monotonic=monotonic,
        )
        if folder is None:
            return "No mounted local wallpaper folder was ready; Wallpapers can select it later."
        if engine.initialize_default_library(home=home, directories=[folder]):
            return f"Activated {folder} with random 15-minute rotation."
        return "The default wallpaper library was not changed because saved preferences took priority."

    # Existing preferences are authoritative. Give their selected volume a short
    # mount-settling window before the loader can correctly pause an unavailable path.
    try:
        saved = json.loads(raw.decode("utf-8"))
        saved_folder = str(saved.get("folder", "")) if isinstance(saved, dict) else ""
    except (UnicodeError, json.JSONDecodeError):
        saved_folder = ""
    if saved_folder:
        _wait_for_image_folder(
            [Path(saved_folder)],
            wait_seconds=wait_seconds,
            sleep=sleep,
            monotonic=monotonic,
        )
    preferences = engine.load_preferences(home)
    if preferences["folder"] and preferences["current"]:
        try:
            engine.restore_current(home=home, attempts=12, retry_delay=0.25)
        except engine.WallpaperError as exc:
            return f"Saved wallpaper could not be restored yet: {exc}"
        if preferences["active"]:
            try:
                engine.set_rotation_active(True, home)
            except engine.WallpaperError as exc:
                return f"Saved wallpaper was restored, but rotation could not start: {exc}"
        return "Restored the saved wallpaper and preserved its rotation preference."
    return "No saved wallpaper image is available; existing wallpaper preferences were preserved."


def _launch(
    command: Sequence[str],
    *,
    which: Callable[[str], str | None],
    launcher: LAUNCHER,
) -> bool:
    executable = which(command[0])
    if not executable:
        return False
    try:
        launcher(
            [executable, *command[1:]],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            start_new_session=True,
            shell=False,
        )
    except OSError:
        return False
    return True


def run_startup(
    *,
    home: Path | None = None,
    project_root: Path | None = None,
    runner: RUNNER = subprocess.run,
    launcher: LAUNCHER = subprocess.Popen,
    which: Callable[[str], str | None] = shutil.which,
    sleep: Callable[[float], None] = time.sleep,
    monotonic: Callable[[], float] = time.monotonic,
    wallpaper_directories: Sequence[Path] | None = None,
    wallpaper_wait_seconds: float = 20.0,
) -> dict[str, object]:
    """Prepare personalization synchronously, then launch the desktop applications."""
    current_home = (home or Path.home()).resolve(strict=True)
    root = project_root or PROJECT_ROOT
    reports: list[str] = []

    # Export the live Wayland session before touching user services.
    imported = [
        name for name in (
            "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "HYPRLAND_INSTANCE_SIGNATURE",
            "DBUS_SESSION_BUS_ADDRESS",
        ) if os.environ.get(name)
    ]
    _run_optional(["systemctl", "--user", "daemon-reload"], runner)
    if imported:
        _run_optional(["systemctl", "--user", "import-environment", *imported], runner)
    _run_optional(["systemctl", "--user", "start", "arch-hyprland-accent-portal.service"], runner)

    try:
        reports.append(_prepare_wallpaper(
            current_home,
            directories=wallpaper_directories,
            wait_seconds=wallpaper_wait_seconds,
            sleep=sleep,
            monotonic=monotonic,
        ))
    except (OSError, ValueError, engine.WallpaperError) as exc:
        reports.append(f"Wallpaper setup needs attention: {exc}")

    # Re-apply the saved appearance on every session so generated stylesheets
    # exist before Waybar starts. The first session gets Dark only when no choice
    # has ever been saved; later Light/Dark/System preferences remain untouched.
    try:
        state = appearance.ensure_default_mode(root=root)
        if not state.get("changed", False):
            appearance.set_mode(str(state["mode"]), root=root)
        reports.append(f"Applied the saved {state['mode']} appearance profile.")
    except (OSError, ValueError, appearance.AppearanceError, KeyError) as exc:
        reports.append(f"Appearance setup needs attention: {exc}")

    monitor_script = root / "scripts" / "settings" / "monitor_auto.py"
    if monitor_script.is_file():
        _run_optional([sys.executable, str(monitor_script)], runner, timeout=20)

    # Do not rely on Waybar's config-file search order: another config file can
    # silently win over config.jsonc. Point it at Ouroboros' exact config and CSS.
    waybar_config = current_home / ".config" / "waybar" / "config.jsonc"
    waybar_style = current_home / ".config" / "waybar" / "style.css"
    if waybar_config.is_file() and waybar_style.is_file():
        _launch(
            ["waybar", "--config", str(waybar_config), "--style", str(waybar_style)],
            which=which,
            launcher=launcher,
        )
    else:
        reports.append("Waybar files are missing; its panel was not started.")

    for command in (
        ("easyeffects", "--service-mode", "--hide-window"),
        ("flatpak", "run", "com.discordapp.Discord"),
        ("steam", "-silent"),
        ("firefox",),
        ("spotify-launcher",),
    ):
        _launch(command, which=which, launcher=launcher)

    return {"status": "started", "reports": tuple(reports)}


def main() -> int:
    result = run_startup()
    print("Ouroboros session initialization complete.")
    for report in result["reports"]:
        print(f"- {report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
