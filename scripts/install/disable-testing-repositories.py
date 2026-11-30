#!/usr/bin/env python3
"""Disable Arch testing repositories without changing stable repository blocks."""
from __future__ import annotations

import argparse
import os
import stat
import tempfile
from pathlib import Path

TESTING = {"core-testing", "extra-testing", "multilib-testing"}
BACKUP_SUFFIX = ".arch-hyprland-desktop.bak"


def sanitized_config(original: str) -> str:
    output: list[str] = []
    section: str | None = None
    for line in original.splitlines(keepends=True):
        stripped = line.lstrip()
        if stripped.startswith("[") and "]" in stripped:
            section = stripped[1:stripped.index("]")]
            if section in TESTING:
                ending = "\n" if line.endswith("\n") else ""
                output.append("# " + line[:-1] + ending if ending else "# " + line)
                continue
        if section in TESTING and stripped and not stripped.startswith("#"):
            ending = "\n" if line.endswith("\n") else ""
            output.append("# " + line[:-1] + ending if ending else "# " + line)
        else:
            output.append(line)
    return "".join(output)


def disable_testing_repositories(path: Path = Path("/etc/pacman.conf")) -> bool:
    if not path.is_absolute():
        raise ValueError("Pacman configuration path must be absolute")
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("Pacman configuration must be a regular, non-symlink file")
    if not os.access(path, os.R_OK | os.W_OK):
        raise PermissionError("Pacman configuration is not readable and writable")
    original = path.read_bytes().decode("utf-8")
    updated = sanitized_config(original)
    if updated == original:
        return False

    backup = Path(str(path) + BACKUP_SUFFIX)\n    if not backup.parent.is_dir():\n        raise RuntimeError("Pacman configuration directory is unavailable")
    if backup.exists() or backup.is_symlink():
        if not backup.is_file() or backup.is_symlink() or backup.read_bytes() != original.encode("utf-8"):
            raise RuntimeError(f"existing backup is not an exact original: {backup}")
    else:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        fd = os.open(backup, flags, stat.S_IMODE(info.st_mode))
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(original.encode("utf-8"))
                stream.flush()
                os.fsync(stream.fileno())
            os.chown(backup, info.st_uid, info.st_gid)
        except BaseException:
            try:
                backup.unlink()
            except OSError:
                pass
            raise

    fd, temporary = tempfile.mkstemp(prefix=".pacman.conf.arch-hyprland-desktop.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(updated)
            stream.flush()
            os.fchmod(stream.fileno(), stat.S_IMODE(info.st_mode))
            os.fchown(stream.fileno(), info.st_uid, info.st_gid)
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="atomically disable testing repositories")
    args = parser.parse_args()
    if not args.apply:
        parser.error("--apply is required")
    if os.geteuid() != 0:
        parser.error("must run as root")
    changed = disable_testing_repositories()
    import subprocess
    result = subprocess.run(["pacman-conf", "--repo-list"], check=True, text=True, capture_output=True)
    active = {line.strip() for line in result.stdout.splitlines() if line.strip()}
    remaining = sorted(active & TESTING)
    if remaining:
        raise SystemExit("Refusing: testing repositories remain enabled: " + ", ".join(remaining))
    if not {"core", "extra"}.issubset(active):
        raise SystemExit("Refusing: stable [core] and [extra] repositories must remain enabled")
    print("Testing repositories disabled; stable repositories preserved." if changed else "Testing repositories already disabled.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
