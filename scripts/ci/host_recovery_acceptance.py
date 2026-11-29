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


def run(*args: str) -> str:
    result = subprocess.run(
        [sys.executable, str(RECOVERY), *args],
        check=False,
        capture_output=True,
        text=True,
        env=os.environ.copy(),
    )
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
    if source.is_symlink() or not source.is_file():
        account_home_matches = pwd.getpwuid(os.geteuid()).pw_dir == str(home)
        config_dir = home / ".config" / "hypr"
        lua_present = (config_dir / "hyprland.lua").is_file()
        conf_present = (config_dir / "hyprland.conf").is_file()
        raise RuntimeError(
            "Allowlisted Lua config unavailable; "
            f"HOME matches account={account_home_matches}, "
            f"Hyprland config directory exists={config_dir.is_dir()}, "
            f"Lua config exists={lua_present}, legacy conf exists={conf_present}. "
            "No snapshot was created."
        )
    before_stat = source.stat()
    before_bytes = source.read_bytes()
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

    after_stat = source.stat()
    unchanged = (
        source.read_bytes() == before_bytes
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
