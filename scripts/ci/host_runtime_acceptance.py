#!/usr/bin/env python3
"""Read-only runtime acceptance for the trusted physical Hyprland workstation."""
from __future__ import annotations

import json
import os
from pathlib import Path
import pwd
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from wallpaper import engine  # noqa: E402
from audio import volume as audio_volume  # noqa: E402


class AcceptanceError(RuntimeError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AcceptanceError(message)


def command(argv: list[str], timeout: int = 8) -> subprocess.CompletedProcess[str]:
    """Run a fixed read-only command with only the live graphical-session variables."""
    environment = {
        "PATH": "/usr/bin:/bin",
        "LANG": "C.UTF-8",
        "HOME": str(Path.home()),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    for key in (
        "XDG_RUNTIME_DIR", "WAYLAND_DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE",
        "DBUS_SESSION_BUS_ADDRESS", "XDG_CONFIG_HOME", "XDG_DATA_HOME",
    ):
        if os.environ.get(key):
            environment[key] = os.environ[key]
    try:
        result = subprocess.run(
            argv, stdin=subprocess.DEVNULL, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout,
            check=False, shell=False, env=environment,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AcceptanceError(f"Read-only command could not complete: {argv[0]}") from exc
    require(len(result.stdout) + len(result.stderr) <= 1024 * 1024,
            f"Read-only command output exceeded the safety limit: {argv[0]}")
    return result


def require_update_timers_active() -> None:
    """Verify the installed system and user automatic-update timers without changing them."""
    require_active("arch-hyprland-auto-update-user.timer")
    system_timer = command(["systemctl", "is-active", "--quiet", "ouroboros-auto-update.timer"])
    require(
        system_timer.returncode == 0,
        "Required system automatic-update timer is not active: ouroboros-auto-update.timer",
    )


def h510_profile_diagnostic() -> str:
    """Report only the H510 hardware row and profile state; never dump other audio streams."""
    devices = command(["wpctl", "list", "audio", "devices"])
    if devices.returncode != 0:
        return "H510 diagnostic: PipeWire could not list audio devices."
    match = None
    for line in devices.stdout.splitlines():
        fields = line.strip().split(maxsplit=1)
        if len(fields) == 2 and fields[0].isdigit() and "h510" in fields[1].casefold():
            if match is not None:
                return "H510 diagnostic: multiple H510 hardware devices are listed; profile selection is ambiguous."
            match = (fields[0], fields[1][:180])
    if match is None:
        return "H510 diagnostic: no H510 hardware row is present in wpctl's audio-device inventory."
    object_id, name = match
    profiles = command(["wpctl", "get-profile", object_id])
    if profiles.returncode != 0:
        return f"H510 device {object_id} ({name}); profile query failed."
    profile_text = " ".join(profiles.stdout.split())
    return f"H510 device {object_id} ({name}); profile state: {profile_text[:900]}"


def require_active(unit: str) -> None:
    result = command(["systemctl", "--user", "is-active", "--quiet", unit])
    require(result.returncode == 0, f"Required user service is not active: {unit}")


def verify_live_session() -> dict[str, object]:
    require(os.geteuid() != 0, "Physical runtime acceptance must never run as root.")
    require(Path(os.environ.get("HOME", "")).resolve(strict=True) == Path.home(),
            "HOME does not match the runner account.")
    require(Path("/etc/os-release").is_file(), "Cannot identify the host operating system.")
    release = Path("/etc/os-release").read_text(encoding="utf-8")
    require('ID=arch' in release.splitlines(), "Physical runtime acceptance requires Arch Linux.")
    require(os.uname().machine == "x86_64", "The configured physical runner requires x86_64.")
    for key in ("WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "HYPRLAND_INSTANCE_SIGNATURE"):
        require(bool(os.environ.get(key)), f"The runner is not inside an active Hyprland session ({key} is missing).")
    require_active("graphical-session.target")
    require_active("arch-hyprland-waybar.service")
    require_active("pipewire.service")
    require_active("wireplumber.service")
    require_update_timers_active()

    waybar_config = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "waybar" / "config.jsonc"
    waybar_style = waybar_config.parent / "style.css"
    require(waybar_config.is_file() and not waybar_config.is_symlink(),
            "The deployed Waybar config is missing or unsafe.")
    require(waybar_style.is_file() and not waybar_style.is_symlink() and waybar_style.stat().st_size > 0,
            "The deployed Waybar stylesheet is missing, empty or unsafe.")
    try:
        config = json.loads(waybar_config.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise AcceptanceError("The live Waybar configuration is not valid JSON.") from exc
    require(isinstance(config, dict), "The live Waybar configuration is not an object.")

    monitors_result = command(["hyprctl", "-j", "monitors"])
    require(monitors_result.returncode == 0, "Hyprland did not return its live monitor inventory.")
    try:
        monitors = json.loads(monitors_result.stdout)
    except json.JSONDecodeError as exc:
        raise AcceptanceError("Hyprland returned malformed monitor JSON.") from exc
    require(isinstance(monitors, list) and bool(monitors),
            "Hyprland reports no connected monitors.")

    audio = command(["wpctl", "status"])
    require(audio.returncode == 0, "PipeWire/WirePlumber status could not be read.")


    try:
        h510_sink = audio_volume.find_verified_h510_sink()
    except audio_volume.VolumeControlError as exc:
        detail = h510_profile_diagnostic()
        raise AcceptanceError(
            f"H510-PRO audio integration check failed: {exc}. {detail}"
        ) from exc
    if h510_sink is not None:
        config_home = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
        deployed_rule = (
            config_home / "wireplumber" / "wireplumber.conf.d"
            / "51-h510-soft-mixer.conf"
        )
        shipped_rule = ROOT / "config/wireplumber/51-h510-soft-mixer.conf"
        require(
            deployed_rule.is_file() and not deployed_rule.is_symlink(),
            "H510-PRO is connected but its WirePlumber software-mixer drop-in is missing or unsafe.",
        )
        require(
            deployed_rule.read_bytes() == shipped_rule.read_bytes(),
            "The installed H510-PRO WirePlumber rule differs from the tested project profile.",
        )
        h510_volume = command(["pactl", "get-sink-volume", h510_sink])
        require(
            h510_volume.returncode == 0
            and "front-left:" in h510_volume.stdout
            and "front-right:" in h510_volume.stdout,
            "H510-PRO final output does not expose both stereo channels.",
        )
        deployed_controller = (
            Path.home() / ".local/lib/arch-hyprland-desktop/settings/current/scripts/audio/volume.py"
        )
        require(
            not deployed_controller.is_symlink(),
            "The H510-aware final-output volume controller path is symlinked and unsafe.",
        )
        if deployed_controller.is_file():
            print("PASS: H510-aware final-output volume controller is deployed.")
        else:
            print("NOTE: this existing user session has not yet received the updated Settings bundle; the next Ouroboros deployment installs the H510 controller.")
        print("PASS: H510-PRO USB identity and WirePlumber software mixer are verified.")
        print("PASS: H510 final PipeWire output exposes independent front-left and front-right channels.")
        print("PASS: runtime acceptance read audio state only; no volume or hardware mixer was changed.")
    else:
        print("NOTE: H510-PRO is not connected; device-specific audio acceptance was skipped.")

    shell = pwd.getpwuid(os.getuid()).pw_shell
    zshrc = Path.home() / ".zshrc"
    require(Path(shell).name == "zsh", "Zsh is not the configured login shell.")
    require(zshrc.is_file() and not zshrc.is_symlink(),
            "The managed Zsh configuration is missing or unsafe.")
    zsh_text = zshrc.read_text(encoding="utf-8")
    require(
        "# >>> Ouroboros managed Zsh configuration >>>" in zsh_text
        and "# <<< Ouroboros managed Zsh configuration <<<" in zsh_text,
        "The managed Ouroboros Zsh block is incomplete.",
    )

    wallpaper_state = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "arch-hyprland-desktop" / "wallpaper.json"
    wallpaper_report = "no wallpaper preference file is present"
    require(not wallpaper_state.is_symlink(), "Wallpaper preference path is symlinked.")
    if wallpaper_state.exists():
        require(wallpaper_state.is_file(),
                "Wallpaper preference path is not a regular file.")
        try:
            preferences = json.loads(wallpaper_state.read_text(encoding="utf-8"))
            preferences = engine.normalize(preferences)
        except (OSError, UnicodeError, json.JSONDecodeError, engine.WallpaperError) as exc:
            raise AcceptanceError("Wallpaper preferences are invalid or unreadable.") from exc
        if preferences["folder"]:
            folder = engine.validate_folder(preferences["folder"])
            images = engine.scan_folder(folder)
            require(bool(images), "The saved wallpaper folder contains no supported local images.")
            if preferences["active"]:
                require_active("arch-hyprland-awww.service")
                require_active("arch-hyprland-wallpaper.timer")
                current_image = Path(preferences["current"]) if preferences["current"] else Path("/")
                require(
                    bool(preferences["current"])
                    and not current_image.is_symlink()
                    and current_image.is_file()
                    and current_image.parent == folder,
                    "Wallpaper rotation is active but its current image is missing, symlinked or outside the selected folder.",
                )
                awww = command(["awww", "query"])
                require(awww.returncode == 0, "The awww wallpaper daemon is not responding.")
                wallpaper_report = f"active rotation in {folder} ({len(images)} images)"
            else:
                wallpaper_report = f"selected library is intentionally paused in {folder} ({len(images)} images)"
        else:
            wallpaper_report = "no folder selected; Wallpapers remains available for manual selection"

    print("PASS: unprivileged Arch x86_64 runner in a live Hyprland session.")
    print("PASS: graphical-session.target and supervised Waybar are active.")
    print(f"PASS: {len(monitors)} connected monitor(s) are visible to Hyprland.")
    print("PASS: PipeWire and WirePlumber are active and readable.")
    print("PASS: Waybar JSON/CSS deployment is present and valid.")
    print("PASS: Zsh login shell and managed prompt configuration are present.")
    print(f"NOTE: wallpaper state: {wallpaper_report}.")
    return {"monitors": len(monitors), "wallpaper": wallpaper_report}


def main() -> int:
    try:
        verify_live_session()
    except (AcceptanceError, engine.WallpaperError, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"PHYSICAL RUNTIME ACCEPTANCE FAILED: {exc}", file=sys.stderr)
        return 1
    print("PHYSICAL RUNTIME ACCEPTANCE PASSED (read-only).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
