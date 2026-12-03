#!/usr/bin/env python3
"""Disable Arch testing repositories safely and idempotently."""
from __future__ import annotations

import glob
import os
import re
import shutil
import stat
import sys
import tempfile
from pathlib import Path

CONFIG = Path("/etc/pacman.conf")
TESTING_REPO = re.compile(r"^(?:testing|core-testing|extra-testing|multilib-testing)$", re.I)
INCLUDE = re.compile(r"^\\s*Include\\s*=\\s*(.*?)\\s*(?:#.*)?$", re.I)
SECTION = re.compile(r"^\\s*\\[([^]]+)\\]\\s*(?:#.*)?$")
MARKER = "# disabled by Ouroboros: testing repository"


def config_files(path: Path, seen: set[Path]) -> list[Path]:
    path = path.resolve()
    if path in seen or not path.is_file():
        return []
    seen.add(path)
    result = [path]
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        raise RuntimeError(f"cannot read Pacman config {path}: {exc}") from exc
    section_name = None
    for line in lines:
        section = SECTION.match(line)
        if section:
            section_name = section.group(1).strip().lower()
            continue
        if section_name != "options" or line.lstrip().startswith("#"):
            continue
        match = INCLUDE.match(line)
        if match:
            pattern = match.group(1).strip().strip('"').strip("'")
            for child in sorted(Path(item) for item in glob.glob(pattern)):
                result.extend(config_files(child, seen))
    return result


def disable_testing_sections(path: Path) -> bool:
    original = path.read_text(encoding="utf-8")
    lines = original.splitlines(keepends=True)
    output: list[str] = []
    in_testing = False
    changed = False
    for line in lines:
        section = SECTION.match(line)
        if section:
            in_testing = bool(TESTING_REPO.fullmatch(section.group(1).strip()))
            if in_testing:
                output.append(MARKER + " [" + section.group(1).strip() + "]\\n")
                changed = True
                continue
        if in_testing:
            if line.strip() and not line.lstrip().startswith("#"):
                output.append("# " + line)
            else:
                output.append(line)
        else:
            output.append(line)
    if not changed:
        return False
    backup = path.with_name(path.name + ".ouroboros-backup")
    if not backup.exists():
        shutil.copy2(path, backup)
    mode = stat.S_IMODE(path.stat().st_mode)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.writelines(output)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    print(f"Disabled testing repository section(s) in {path}; backup: {backup}")
    return True


def main() -> int:
    if os.geteuid() != 0:
        print("Refusing: testing repositories can only be disabled by root.", file=sys.stderr)
        return 2
    try:
        files = config_files(CONFIG, set())
        changed = sum(disable_testing_sections(path) for path in files)
    except (OSError, RuntimeError) as exc:
        print(f"Refusing: {exc}", file=sys.stderr)
        return 3
    if changed:
        print(f"Disabled testing repository configuration in {changed} file(s).")
    else:
        print("No enabled Arch testing repository sections found.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
