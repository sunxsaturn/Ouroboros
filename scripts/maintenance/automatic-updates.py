#!/usr/bin/env python3
"""Run unattended, isolated Arch and Flatpak updates under systemd timers.

The system scope updates the complete Arch system and each system Flatpak ref.
The user scope updates each user Flatpak ref. Failures are isolated per source
and per Flatpak ref; the next scheduled run retries them. No reboot is triggered.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

MAX_REFS = 1000
MAX_MESSAGE = 600
REF_PATTERN = re.compile(r"^(?:app|runtime)/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
SYSTEM_STATE = Path("/var/lib/ouroboros/automatic-updates")
SYSTEM_LOCK = Path("/run/ouroboros/automatic-updates.lock")
COMMAND_TIMEOUT = 90 * 60


class AutoUpdateError(RuntimeError):
    """An unattended update could not safely start or publish its status."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _message(*parts: str) -> str:
    return " ".join(" ".join(part for part in parts if part).split())[:MAX_MESSAGE]


def _environment(scope: str) -> dict[str, str]:
    env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}
    if scope == "system":
        env["HOME"] = "/root"
        env["XDG_CACHE_HOME"] = "/var/cache/flatpak"
    else:
        env["HOME"] = os.environ.get("HOME", str(Path.home()))
        for key in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_RUNTIME_DIR"):
            if key in os.environ:
                env[key] = os.environ[key]
        runtime = env.get("XDG_RUNTIME_DIR")
        if runtime:
            env["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={runtime}/bus"
    return env


def _run(
    argv: list[str],
    *,
    runner: Callable = subprocess.run,
    timeout: int = COMMAND_TIMEOUT,
    scope: str,
) -> dict[str, str]:
    try:
        result = runner(
            argv,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
            shell=False,
            env=_environment(scope),
        )
    except subprocess.TimeoutExpired:
        return {"status": "failed", "message": f"{Path(argv[0]).name} timed out."}
    except OSError as exc:
        return {"status": "failed", "message": f"{Path(argv[0]).name} could not run: {type(exc).__name__}."}

    output = _message(result.stdout or "", result.stderr or "")
    if result.returncode != 0:
        return {
            "status": "failed",
            "message": output or f"{Path(argv[0]).name} exited with status {result.returncode}.",
        }
    lowered = output.casefold()
    status = "no_updates" if any(
        marker in lowered for marker in ("nothing to do", "there is nothing to do", "no updates")
    ) else "completed"
    return {"status": status, "message": output or "Update check completed."}


def _flatpak_refs(
    flatpak: str,
    installation: str,
    *,
    runner: Callable = subprocess.run,
) -> tuple[list[str], dict[str, str] | None]:
    if installation not in {"--user", "--system"}:
        raise AutoUpdateError("Unknown Flatpak installation scope.")
    scope = "user" if installation == "--user" else "system"
    try:
        completed = runner(
            [flatpak, installation, "list", "--columns=ref"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            check=False,
            shell=False,
            env=_environment(scope),
        )
    except subprocess.TimeoutExpired:
        return [], {"status": "failed", "message": "Flatpak ref listing timed out."}
    except OSError as exc:
        return [], {"status": "failed", "message": f"Flatpak ref listing failed: {type(exc).__name__}."}
    if completed.returncode != 0:
        return [], {"status": "failed", "message": _message(completed.stdout or "", completed.stderr or "")}
    refs: list[str] = []
    for raw in (completed.stdout or "").splitlines():
        value = raw.strip()
        if value and REF_PATTERN.fullmatch(value):
            refs.append(value)
    refs = list(dict.fromkeys(refs))
    if len(refs) > MAX_REFS:
        return [], {"status": "failed", "message": f"Refusing to process more than {MAX_REFS} Flatpak refs."}
    return refs, None


def update_flatpak_scope(
    installation: str,
    *,
    runner: Callable = subprocess.run,
    which: Callable = shutil.which,
) -> dict[str, object]:
    if installation not in {"--user", "--system"}:
        raise AutoUpdateError("Unknown Flatpak installation scope.")
    flatpak = which("flatpak", path="/usr/bin:/bin")
    if not flatpak:
        return {"status": "unavailable", "message": "Flatpak is not installed.", "refs": []}

    refs, listing_error = _flatpak_refs(flatpak, installation, runner=runner)
    if listing_error is not None:
        return {"status": "failed", "message": listing_error["message"], "refs": []}
    results: list[dict[str, str]] = []
    scope_name = "user" if installation == "--user" else "system"
    for ref in refs:
        result = _run(
            [flatpak, installation, "update", "--assumeyes", "--noninteractive", ref],
            runner=runner,
            timeout=COMMAND_TIMEOUT,
            scope=scope_name,
        )
        results.append({"ref": ref, **result})
    failed = sum(item["status"] == "failed" for item in results)
    completed = sum(item["status"] == "completed" for item in results)
    if failed:
        overall = "partial" if completed or len(results) > failed else "failed"
        message = f"{failed} of {len(results)} Flatpak refs failed; successful refs were still updated."
    elif completed:
        overall = "completed"
        message = f"Updated or confirmed {len(results)} Flatpak refs."
    else:
        overall = "no_updates"
        message = "No Flatpak refs are installed in this scope." if not refs else "All Flatpak refs are current."
    return {"status": overall, "message": message, "refs": results}


def run_scope(
    scope: str,
    *,
    runner: Callable = subprocess.run,
    which: Callable = shutil.which,
) -> dict[str, object]:
    if scope not in {"system", "user"}:
        raise AutoUpdateError("Choose the system or user update scope.")
    results: dict[str, object] = {}
    if scope == "system":
        pacman = which("pacman", path="/usr/bin:/bin")
        if pacman:
            results["arch"] = _run(
                [pacman, "-Syu", "--noconfirm"],
                runner=runner,
                timeout=COMMAND_TIMEOUT,
                scope="system",
            )
        else:
            results["arch"] = {"status": "unavailable", "message": "Pacman is not installed."}
        # The system Flatpak scope is deliberately isolated from pacman and
        # every individual ref. One broken app (for example Heroic) cannot
        # prevent the remaining refs or the Arch transaction from running.
        results["flatpak_system"] = update_flatpak_scope("--system", runner=runner, which=which)
    else:
        results["flatpak_user"] = update_flatpak_scope("--user", runner=runner, which=which)

    failed = any(
        result.get("status") in {"failed", "partial"}
        for result in results.values()
        if isinstance(result, dict)
    )
    unavailable = any(
        result.get("status") == "unavailable"
        for result in results.values()
        if isinstance(result, dict)
    )
    overall = "partial" if failed or unavailable else "completed"
    if all(result.get("status") == "no_updates" for result in results.values() if isinstance(result, dict)):
        overall = "no_updates"
    return {
        "schema": 1,
        "scope": scope,
        "completed_at": _now(),
        "status": overall,
        "results": results,
        "reboot_required": False,
    }


def _safe_directory(path: Path, expected_uid: int, mode: int) -> None:
    if path.is_symlink():
        raise AutoUpdateError(f"Refusing a symlinked update state directory: {path}")
    path.mkdir(parents=True, exist_ok=True, mode=mode)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != expected_uid or info.st_mode & 0o022:
        raise AutoUpdateError(f"Update state directory ownership or permissions are unsafe: {path}")
    os.chmod(path, mode)


def _state_paths(scope: str) -> tuple[Path, Path, int, int]:
    if scope == "system":
        return SYSTEM_STATE, SYSTEM_LOCK, 0, 0o644
    try:
        home = Path.home().resolve(strict=True)
    except OSError as exc:
        raise AutoUpdateError("The user home directory is unavailable.") from exc
    configured = os.environ.get("XDG_STATE_HOME")
    state_home = Path(configured) if configured else home / ".local" / "state"
    if not state_home.is_absolute():
        raise AutoUpdateError("XDG_STATE_HOME must be absolute.")
    state_home = Path(os.path.abspath(state_home))
    if state_home == home or home not in state_home.parents:
        raise AutoUpdateError("User update state must remain inside the home directory.")
    current = home
    for part in state_home.relative_to(home).parts:
        current = current / part
        if current.is_symlink():
            raise AutoUpdateError("A symlink in the user update state path is refused.")
        if not current.exists():
            current.mkdir(mode=0o700)
        info = current.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022:
            raise AutoUpdateError("A user update state directory has unsafe ownership or permissions.")
    state = state_home / "ouroboros" / "automatic-updates"
    lock = Path(os.environ.get("XDG_RUNTIME_DIR", str(state_home / "ouroboros"))) / "ouroboros-auto-updates.lock"
    return state, lock, os.getuid(), 0o600


def _publish_report(directory: Path, payload: dict[str, object], expected_uid: int, mode: int) -> Path:
    directory_mode = 0o755 if expected_uid == 0 else 0o700
    _safe_directory(directory, expected_uid, directory_mode)
    target = directory / f"latest-{payload['scope']}.json"
    if target.is_symlink() or (target.exists() and not target.is_file()):
        raise AutoUpdateError("The latest update report target is unsafe.")
    raw = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
    descriptor, temporary = tempfile.mkstemp(prefix=".latest-", dir=directory)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, target)
        fd = os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
    return target


def _acquire_lock(path: Path, expected_uid: int):
    parent = path.parent
    if parent.is_symlink() or not parent.is_dir():
        raise AutoUpdateError("The update lock directory is unsafe.")
    parent_info = parent.lstat()
    if not stat.S_ISDIR(parent_info.st_mode) or parent_info.st_uid != expected_uid or parent_info.st_mode & 0o022:
        raise AutoUpdateError("The update lock directory ownership or permissions are unsafe.")
    flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    descriptor = os.open(path, flags, 0o600)
    info = os.fstat(descriptor)
    if not stat.S_ISREG(info.st_mode) or info.st_uid != expected_uid or info.st_mode & 0o077:
        os.close(descriptor)
        raise AutoUpdateError("The update lock file is unsafe.")
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(descriptor)
        return None
    return descriptor


def execute(scope: str, *, runner: Callable = subprocess.run, which: Callable = shutil.which) -> int:
    required_uid = 0 if scope == "system" else os.getuid()
    if scope == "system" and os.geteuid() != 0:
        print("Refusing: system updates must run from the root-owned systemd service.", file=sys.stderr)
        return 3
    if scope == "user" and os.geteuid() == 0:
        print("Refusing: user Flatpak updates must run as the desktop user.", file=sys.stderr)
        return 3
    state_dir, lock_path, expected_uid, report_mode = _state_paths(scope)
    if scope == "system":
        _safe_directory(state_dir.parent, 0, 0o755)
        _safe_directory(state_dir, 0, 0o755)
        if lock_path.parent.is_symlink():
            raise AutoUpdateError("The system lock directory is symlinked.")
        lock_path.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
        parent_info = lock_path.parent.lstat()
        if not stat.S_ISDIR(parent_info.st_mode) or parent_info.st_uid != 0 or parent_info.st_mode & 0o022:
            raise AutoUpdateError("The system lock directory must be root-owned and not group/world writable.")
    else:
        _safe_directory(state_dir.parent, expected_uid, 0o700)
        _safe_directory(state_dir, expected_uid, 0o700)
    lock_fd = _acquire_lock(lock_path, expected_uid)
    if lock_fd is None:
        print(f"Ouroboros {scope} updater skipped: another update transaction is already running.")
        return 0
    try:
        report = run_scope(scope, runner=runner, which=which)
        target = _publish_report(state_dir, report, expected_uid, report_mode)
        print(f"Ouroboros {scope} automatic updates: {report['status']}. Report: {target}")
        for source, result in report["results"].items():
            print(f"  {source}: {result.get('status')} — {result.get('message')}")
            for ref in result.get("refs", []):
                if ref.get("status") == "failed":
                    print(f"    FAILED {ref.get('ref')}: {ref.get('message')}")
        return 1 if report["status"] in {"failed", "partial"} else 0
    finally:
        os.close(lock_fd)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--system", action="store_true", help="run Arch and system Flatpak updates as root")
    group.add_argument("--user", action="store_true", help="run user Flatpak updates as the desktop user")
    args = parser.parse_args(argv)
    try:
        return execute("system" if args.system else "user")
    except (AutoUpdateError, OSError, ValueError) as exc:
        print(f"Ouroboros automatic updater refused to continue: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 4


if __name__ == "__main__":
    raise SystemExit(main())
