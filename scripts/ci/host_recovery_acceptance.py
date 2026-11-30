#!/usr/bin/env python3
"""Non-destructive acceptance against the real Arch user's Hyprland config."""
from __future__ import annotations

import argparse
import os
import pwd
import re
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RECOVERY = ROOT / "scripts" / "maintenance" / "backup-recovery.py"
RELATIVE = Path(".config/hypr/hyprland.lua")
BACKUPS = Path(".local/share/arch-hyprland-desktop/backups")
MAX_CONFIG_BYTES = 1024 * 1024
MAX_COMMAND_OUTPUT_BYTES = 256 * 1024
COMMAND_TIMEOUT_SECONDS = 20


def read_config_snapshot(source: Path) -> tuple[os.stat_result, bytes]:
    flags = (
        os.O_RDONLY
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0)
        | getattr(os, "O_CLOEXEC", 0)
    )
    try:
        descriptor = os.open(source, flags)
    except OSError:
        raise RuntimeError("The active Hyprland config could not be opened safely.") from None
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_CONFIG_BYTES:
            raise RuntimeError("The active Hyprland config is not a bounded regular file.")
        data = stream.read(MAX_CONFIG_BYTES + 1)
        after = os.fstat(stream.fileno())
    identity_before = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
    identity_after = (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)
    if len(data) != info.st_size or len(data) > MAX_CONFIG_BYTES or identity_before != identity_after:
        raise RuntimeError("The active Hyprland config changed while it was being read.")
    return after, data


def run(*args: str) -> str:
    try:
        result = subprocess.run(
            [sys.executable, str(RECOVERY), *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=COMMAND_TIMEOUT_SECONDS,
            check=False,
            shell=False,
            env={
                "PATH": "/usr/bin:/bin",
                "LANG": "C.UTF-8",
                "HOME": str(Path.home()),
                "PYTHONDONTWRITEBYTECODE": "1",
            },
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError("A recovery CLI acceptance command timed out.") from None
    except OSError:
        raise RuntimeError("A recovery CLI acceptance command could not start.") from None
    output_size = len(result.stdout.encode("utf-8", errors="replace")) + len(
        result.stderr.encode("utf-8", errors="replace")
    )
    if output_size > MAX_COMMAND_OUTPUT_BYTES:
        raise RuntimeError("A recovery CLI acceptance command exceeded its output limit.")
    if result.returncode:
        raise RuntimeError("A recovery CLI acceptance command failed.")
    return result.stdout


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true", help="run from the active user's terminal")
    args = parser.parse_args()
    if os.geteuid() == 0:
        raise RuntimeError("Refusing to run as root.")
    home = Path(os.environ["HOME"])
    if not home.is_absolute() or Path.home() != home:
        raise RuntimeError("HOME does not match the executing user's home.")
    if home == Path("/mnt/storage") or Path("/mnt/storage") in home.parents:
        raise RuntimeError("Refusing a protected home location.")
    if pwd.getpwuid(os.geteuid()).pw_dir != str(home):
        raise RuntimeError("HOME does not match the account database.")
    if not args.local and os.environ.get("GITHUB_REF") != "refs/heads/host-acceptance/alpha56":
        raise RuntimeError("Refusing an unexpected workflow ref.")
    os_release = Path("/etc/os-release").read_text(encoding="utf-8")
    if not re.search(r"^ID=arch$", os_release, re.MULTILINE):
        raise RuntimeError("This host acceptance requires the intended Arch Linux workstation.")

    source = home / RELATIVE
    for component in (home / ".config", home / ".config" / "hypr"):
        if component.is_symlink():
            raise RuntimeError("The active Hyprland config path contains a symlink.")
    if source.is_symlink() or not source.is_file():
        raise RuntimeError("The allowlisted Hyprland Lua config is unavailable; no snapshot was created.")
    before_stat, before_bytes = read_config_snapshot(source)
    before_mode = stat.S_IMODE(before_stat.st_mode)
    if before_mode not in (0o600, 0o640, 0o644):
        raise RuntimeError("The active config has an unsupported permission mode.")

    status = run("status")
    if "No pending restore transaction." not in status:
        raise RuntimeError("A pending restore transaction exists; refusing acceptance.")

    created = run("create")
    match = re.search(r"^Snapshot created and verified: (.+)$", created, re.MULTILINE)
    if not match:
        raise RuntimeError("Snapshot creation did not return the expected confirmation.")
    snapshot = Path(match.group(1))
    if not snapshot.is_absolute():
        raise RuntimeError("Snapshot path was not absolute.")
    try:
        relative_snapshot = snapshot.relative_to(home)
    except ValueError as exc:
        raise RuntimeError("Snapshot was published outside the user's home.") from exc
    if not relative_snapshot.is_relative_to(BACKUPS) or snapshot.is_symlink() or not snapshot.is_dir():
        raise RuntimeError("Snapshot location or directory type is unsafe.")

    if stat.S_IMODE((home / BACKUPS).stat().st_mode) != 0o700:
        raise RuntimeError("Backup root is not private (mode 0700).")
    if stat.S_IMODE(snapshot.stat().st_mode) != 0o700:
        raise RuntimeError("Snapshot directory is not private (mode 0700).")
    manifest = snapshot / "manifest.json"
    payload = snapshot / "files" / RELATIVE
    for item in (manifest, payload):
        info = item.stat()
        if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600:
            raise RuntimeError("Snapshot manifest or payload is not a private regular file.")

    verified = run("verify", str(snapshot))
    if "PASS: 1 allowlisted file(s) verified." not in verified:
        raise RuntimeError("Snapshot verification did not confirm exactly one file.")

    plan = run("restore", str(snapshot))
    if "PLAN ONLY:" not in plan or "No files changed." not in plan:
        raise RuntimeError("Restore did not remain strictly plan-only.")

    final_status = run("status")
    if "No pending restore transaction." not in final_status:
        raise RuntimeError("A restore journal appeared during read-only acceptance.")

    after_stat, after_bytes = read_config_snapshot(source)
    unchanged = (
        after_bytes == before_bytes
        and stat.S_IMODE(after_stat.st_mode) == before_mode
        and (before_stat.st_dev, before_stat.st_ino, before_stat.st_size,
             before_stat.st_mtime_ns, before_stat.st_ctime_ns)
        == (after_stat.st_dev, after_stat.st_ino, after_stat.st_size,
            after_stat.st_mtime_ns, after_stat.st_ctime_ns)
    )
    if not unchanged:
        raise RuntimeError("The active Hyprland config changed during acceptance.")

    print("PASS: real-host snapshot creation and verification.")
    print("PASS: private backup directory, manifest and payload permissions.")
    print("PASS: restore plan-only; no live configuration replacement.")
    print("PASS: active config bytes, inode, mode and timestamps unchanged.")
    print("PASS: no pending restore transaction before or after the test.")
    print("A private safety snapshot was retained in the user's backup directory.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        print(f"HOST ACCEPTANCE REFUSED: {exc}", file=sys.stderr)
        raise SystemExit(1)
