#!/usr/bin/env python3
"""Select each active display's highest resolution, then highest refresh mode.

Hyprland must have started before this helper runs so its monitor inventory
contains the actual mode list exposed by DRM/KMS. Saved Hyprland Studio display
profiles always take precedence and are never overridden.
"""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

OUTPUT_PATTERN = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
MODE_PATTERN = re.compile(
    r"([0-9]{3,5})x([0-9]{3,5})@([0-9]{1,3}(?:\.[0-9]{1,3})?)(?:Hz)?"
)
VALID_SCHEMAS = {1, 2, 3}
VERIFY_TIMEOUT = 8.0
POLL_INTERVAL = 0.15


class MonitorAutoError(RuntimeError):
    """A monitor inventory or mode transaction could not be completed safely."""


def parse_mode(value: object) -> tuple[int, int, float] | None:
    """Parse one compositor-reported resolution@refresh mode."""
    if not isinstance(value, str):
        return None
    match = MODE_PATTERN.fullmatch(value.strip())
    if match is None:
        return None
    width, height, refresh = int(match.group(1)), int(match.group(2)), float(match.group(3))
    if not 320 <= width <= 16384 or not 200 <= height <= 16384:
        return None
    if not math.isfinite(refresh) or not 1 <= refresh <= 1000:
        return None
    return width, height, refresh


def format_mode(width: int, height: int, refresh: float) -> str:
    refresh_text = f"{refresh:.3f}".rstrip("0").rstrip(".")
    return f"{width}x{height}@{refresh_text}"


def select_best_mode(available_modes: object) -> str | None:
    """Prefer pixel area, then width/height, then refresh at that resolution.

    A faster lower-resolution mode never outranks a higher-resolution mode.
    When resolution is identical, the highest compositor-advertised refresh
    rate wins.
    """
    if not isinstance(available_modes, list):
        return None
    candidates = []
    for raw in available_modes[:256]:
        parsed = parse_mode(raw)
        if parsed is None:
            continue
        width, height, refresh = parsed
        candidates.append((width * height, width, height, refresh))
    if not candidates:
        return None
    area, width, height, refresh = max(candidates)
    return format_mode(width, height, refresh)


def studio_monitor_profiles(state: object) -> dict[str, str]:
    """Return explicit Studio output/mode pairs; reject corrupt state."""
    if not isinstance(state, dict) or state.get("schema") not in VALID_SCHEMAS:
        raise MonitorAutoError("Saved Hyprland Studio preferences have an unsupported schema.")
    profiles = state.get("monitors", [])
    if not isinstance(profiles, list) or len(profiles) > 16:
        raise MonitorAutoError("Saved Hyprland Studio display profiles are invalid.")
    outputs: dict[str, str] = {}
    for profile in profiles:
        if not isinstance(profile, dict):
            raise MonitorAutoError("A saved Hyprland Studio display profile is invalid.")
        output = profile.get("output")
        mode = profile.get("mode")
        parsed_mode = parse_mode(mode)
        if (
            not isinstance(output, str)
            or OUTPUT_PATTERN.fullmatch(output) is None
            or parsed_mode is None
        ):
            raise MonitorAutoError("A saved Hyprland Studio display profile is invalid.")
        if output in outputs:
            raise MonitorAutoError("A saved Hyprland Studio display output is duplicated.")
        outputs[output] = format_mode(*parsed_mode)
    return outputs


def studio_monitor_outputs(state: object) -> set[str]:
    """Return outputs with explicit saved Studio profiles; reject corrupt state."""
    return set(studio_monitor_profiles(state))


def load_studio_monitor_profiles(home: Path | None = None) -> dict[str, str]:
    """Read saved Studio profiles without following symlinks or leaving the home."""
    current_home = (home or Path.home()).resolve(strict=True)
    config_value = os.environ.get("XDG_CONFIG_HOME")
    config_home = Path(config_value) if config_value else current_home / ".config"
    if not config_home.is_absolute():
        raise MonitorAutoError("XDG_CONFIG_HOME must be an absolute path.")
    config_home = Path(os.path.abspath(config_home))
    if config_home != current_home and current_home not in config_home.parents:
        raise MonitorAutoError("Refusing to inspect Studio preferences outside the user's home.")
    state_path = config_home / "arch-hyprland-desktop" / "hyprland-studio.json"
    current = current_home
    for part in state_path.relative_to(current_home).parts:
        current = current / part
        if current.is_symlink():
            raise MonitorAutoError("Refusing a symlink in the Hyprland Studio preferences path.")
    try:
        raw = state_path.read_bytes()
    except FileNotFoundError:
        return {}
    except OSError as exc:
        raise MonitorAutoError("Could not read Hyprland Studio preferences safely.") from exc
    try:
        state = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise MonitorAutoError("Hyprland Studio preferences are invalid; no display modes were changed.") from exc
    return studio_monitor_profiles(state)


def load_studio_monitor_outputs(home: Path | None = None) -> set[str]:
    return set(load_studio_monitor_profiles(home))


def _hyprctl(arguments: list[str], timeout: float = 4.0) -> str:
    executable = shutil.which("hyprctl", path="/usr/bin:/bin")
    if not executable:
        raise MonitorAutoError("hyprctl is unavailable; no display modes were changed.")
    inherited = (
        "HOME", "XDG_RUNTIME_DIR", "WAYLAND_DISPLAY",
        "HYPRLAND_INSTANCE_SIGNATURE", "XDG_CONFIG_HOME",
    )
    environment = {key: os.environ[key] for key in inherited if key in os.environ}
    environment.update({"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"})
    try:
        result = subprocess.run(
            [executable, *arguments],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
            shell=False,
            env=environment,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise MonitorAutoError("Hyprland did not respond to monitor auto-selection.") from exc
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip() or "unknown hyprctl error"
        raise MonitorAutoError(f"Hyprland rejected monitor auto-selection: {detail[:240]}")
    return result.stdout.strip()


def monitor_inventory() -> list[dict[str, object]]:
    try:
        payload = json.loads(_hyprctl(["-j", "monitors", "all"]))
    except (json.JSONDecodeError, TypeError) as exc:
        raise MonitorAutoError("Hyprland returned an invalid monitor inventory.") from exc
    if not isinstance(payload, list) or len(payload) > 16:
        raise MonitorAutoError("Hyprland returned an unsupported monitor inventory.")
    return [item for item in payload if isinstance(item, dict)]


def _current_mode(monitor: dict[str, object]) -> str | None:
    width, height, refresh = (
        monitor.get("width"), monitor.get("height"), monitor.get("refreshRate")
    )
    if any(
        isinstance(value, bool) or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
        for value in (width, height, refresh)
    ):
        return None
    if not float(width).is_integer() or not float(height).is_integer():
        return None
    parsed = parse_mode(f"{int(width)}x{int(height)}@{float(refresh):.3f}")
    if parsed is None:
        return None
    return format_mode(*parsed)


def _is_current_mode(monitor: dict[str, object], requested: str) -> bool:
    parsed = parse_mode(requested)
    current = _current_mode(monitor)
    if parsed is None or current is None:
        return False
    actual = parse_mode(current)
    return bool(
        actual
        and actual[0] == parsed[0]
        and actual[1] == parsed[1]
        and math.isclose(actual[2], parsed[2], rel_tol=0.0, abs_tol=0.15)
    )


def _find_monitor(output: str) -> dict[str, object] | None:
    return next(
        (item for item in monitor_inventory() if item.get("name") == output),
        None,
    )


def _wait_for_mode(output: str, requested: str) -> bool:
    deadline = time.monotonic() + VERIFY_TIMEOUT
    while True:
        try:
            current = _find_monitor(output)
        except MonitorAutoError:
            current = None
        if current is not None and not current.get("disabled", False) and _is_current_mode(current, requested):
            return True
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return False
        time.sleep(min(POLL_INTERVAL, remaining))


def _rollback_monitor(output: str, previous: dict[str, object]) -> None:
    previous_mode = _current_mode(previous)
    if previous_mode is None:
        raise MonitorAutoError(f"Cannot restore {output}: its previous mode was not readable.")
    x, y = previous.get("x", 0), previous.get("y", 0)
    scale = previous.get("scale", 1.0)
    if any(isinstance(value, bool) or not isinstance(value, int) for value in (x, y)):
        x, y = 0, 0
    if isinstance(scale, bool) or not isinstance(scale, (int, float)) or not math.isfinite(float(scale)):
        scale = 1.0
    _hyprctl([
        "keyword", "monitor",
        f"{output},{previous_mode},{int(x)}x{int(y)},{float(scale):.2f}",
    ])
    if not _wait_for_mode(output, previous_mode):
        raise MonitorAutoError(f"Could not verify restoration of {output} to {previous_mode}.")


def _valid_active_monitor(monitor: dict[str, object]) -> str | None:
    output = monitor.get("name")
    if (
        not isinstance(output, str)
        or OUTPUT_PATTERN.fullmatch(output) is None
        or monitor.get("disabled", False) is True
    ):
        return None
    return output


def select_modes(dry_run: bool = False, check: bool = False) -> int:
    """Select or verify the best mode for each active, uncustomized output."""
    try:
        studio_profiles = load_studio_monitor_profiles()
        initial = monitor_inventory()
    except (MonitorAutoError, OSError, ValueError) as exc:
        print(f"Monitor auto-selection skipped: {exc}", file=sys.stderr)
        return 1

    processed = 0
    failed = False
    for monitor in initial:
        output = _valid_active_monitor(monitor)
        if output is None:
            continue
        best = select_best_mode(monitor.get("availableModes"))
        expected = studio_profiles.get(output, best)
        current = _current_mode(monitor)
        if expected is None:
            print(f"SKIP {output}: Hyprland did not report any usable display modes.")
            continue
        processed += 1
        if _is_current_mode(monitor, expected):
            if output in studio_profiles:
                print(f"PASS {output}: saved Studio mode {expected} is active.")
            else:
                print(f"PASS {output}: highest advertised resolution/refresh {expected} is active.")
            continue
        if check:
            print(
                f"FAIL {output}: active mode {current or 'unknown'}; "
                f"expected {'saved Studio mode' if output in studio_profiles else 'best advertised mode'} "
                f"{expected}.",
                file=sys.stderr,
            )
            failed = True
            continue
        if output in studio_profiles:
            print(
                f"SKIP {output}: saved Studio mode {expected} takes priority; "
                f"current mode is {current or 'unknown'}.",
                file=sys.stderr,
            )
            continue
        if dry_run:
            print(f"PLAN {output}: {current or 'unknown'} -> {expected} (highest resolution, then refresh).")
            continue
        try:
            scale = monitor.get("scale", 1.0)
            if isinstance(scale, bool) or not isinstance(scale, (int, float)) or not math.isfinite(float(scale)):
                scale = 1.0
            x, y = monitor.get("x", 0), monitor.get("y", 0)
            if any(isinstance(value, bool) or not isinstance(value, int) for value in (x, y)):
                x, y = 0, 0
            # hyprctl's runtime monitor keyword accepts explicit layout coordinates.
            # Preserve the compositor's current position instead of using the config-only
            # "auto" position token during a live mode transaction.
            _hyprctl([
                "keyword", "monitor",
                f"{output},{expected},{int(x)}x{int(y)},{float(scale):.2f}",
            ])
            if not _wait_for_mode(output, expected):
                raise MonitorAutoError(f"{output} did not settle at the requested mode {expected}.")
            print(f"PASS {output}: selected and verified {expected}.")
        except MonitorAutoError as exc:
            failed = True
            try:
                _rollback_monitor(output, monitor)
                print(
                    f"ROLLBACK {output}: {exc} Previous mode {current or 'unknown'} restored.",
                    file=sys.stderr,
                )
            except MonitorAutoError as rollback_exc:
                print(
                    f"ERROR {output}: {exc} Restoration also failed: {rollback_exc}",
                    file=sys.stderr,
                )
    if processed == 0:
        print("PASS: no active display needed automatic mode selection.")
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Choose each active display's highest resolution and refresh rate."
    )
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument(
        "--dry-run",
        action="store_true",
        help="show the selected mode for each output without changing display settings",
    )
    actions.add_argument(
        "--check",
        action="store_true",
        help="verify that each output is using its Studio profile or the best advertised mode",
    )
    args = parser.parse_args()
    return select_modes(dry_run=args.dry_run, check=args.check)


if __name__ == "__main__":
    raise SystemExit(main())
