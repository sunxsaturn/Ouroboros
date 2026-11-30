#!/usr/bin/env python3
"""Capture a read-only Pacman package inventory before project upgrades.

The inventory is local metadata only. It does not download, install, remove,
upgrade, downgrade, or restore packages. Foreign-to-sync-database packages are
labelled as such; this does not imply that they came from the AUR.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKUP_SCRIPT = HERE / "backup-recovery.py"
SPEC = importlib.util.spec_from_file_location("backup_recovery", BACKUP_SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Cannot load the backup safety module.")
BACKUP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BACKUP)

PACKAGE_NAME = re.compile(r"^[A-Za-z0-9@._+:-]+$")


def package_rows(output: str, label: str) -> dict[str, str]:
    rows: dict[str, str] = {}
    for line in output.splitlines():
        fields = line.split()
        if len(fields) != 2 or PACKAGE_NAME.fullmatch(fields[0]) is None:
            raise ValueError(f"Invalid {label} package inventory row.")
        if fields[0] in rows:
            raise ValueError(f"Duplicate package in {label} inventory.")
        rows[fields[0]] = fields[1]
    return rows


def package_names(output: str, label: str) -> set[str]:
    names: set[str] = set()
    for line in output.splitlines():
        name = line.strip()
        if not name or len(name.split()) != 1 or PACKAGE_NAME.fullmatch(name) is None:
            raise ValueError(f"Invalid {label} package inventory row.")
        if name in names:
            raise ValueError(f"Duplicate package in {label} inventory.")
        names.add(name)
    return names


def collect_inventory() -> dict:
    all_result = subprocess.run(
        ["pacman", "-Q"], check=True, capture_output=True, text=True
    )
    explicit_result = subprocess.run(
        ["pacman", "-Qqe"], check=True, capture_output=True, text=True
    )
    # Pacman returns status 1 with no output when -Qm finds no foreign
    # packages. Treat only that exact empty result as an empty set; retain
    # fail-closed behavior for every other nonzero result.
    foreign_result = subprocess.run(
        ["pacman", "-Qm"], check=False, capture_output=True, text=True
    )
    if foreign_result.returncode == 1 and not foreign_result.stdout and not foreign_result.stderr:
        foreign_output = ""
    elif foreign_result.returncode == 0:
        foreign_output = foreign_result.stdout
    else:
        raise subprocess.CalledProcessError(
            foreign_result.returncode,
            ["pacman", "-Qm"],
            output=foreign_result.stdout,
            stderr=foreign_result.stderr,
        )
    installed = package_rows(all_result.stdout, "installed")
    explicit = package_names(explicit_result.stdout, "explicit")
    foreign = set(package_rows(foreign_output, "foreign"))
    if not explicit.issubset(installed) or not foreign.issubset(installed):
        raise ValueError("Pacman returned inconsistent package inventory data.")

    packages = [
        {
            "name": name,
            "version": version,
            "install_reason": "explicit" if name in explicit else "dependency",
            "foreign_to_sync_databases": name in foreign,
        }
        for name, version in sorted(installed.items())
    ]
    return {
        "format_version": 1,
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "architecture": platform.machine(),
        "source": "local-pacman-read-only-queries",
        "package_count": len(packages),
        "explicit_package_count": len(explicit),
        "foreign_package_count": len(foreign),
        "packages": packages,
    }


def write_inventory(inventory: dict) -> Path:
    home = BACKUP.home_dir()
    directory = BACKUP.ensure_inside_home(
        home / ".local/share/arch-hyprland-desktop/inventories", home
    )
    BACKUP.reject_symlink_components(directory, home)
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    BACKUP.reject_symlink_components(directory, home)
    if directory.is_symlink() or not directory.is_dir():
        raise BACKUP.SafetyError("Inventory destination is not a safe directory.")
    directory.chmod(0o700)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    target = directory / f"pacman-{stamp}.json"
    fd, temporary = tempfile.mkstemp(prefix=".inventory-", dir=directory)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(inventory, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
        BACKUP.fsync_directory(directory)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise
    return target


def main() -> int:
    argparse.ArgumentParser(description=__doc__).parse_args()
    if os.geteuid() == 0:
        print("Refusing: run as the normal desktop user, never with sudo.", file=sys.stderr)
        return 3
    try:
        inventory = collect_inventory()
        target = write_inventory(inventory)
        print(
            f"Package inventory saved: {target} "
            f"({inventory['package_count']} packages; "
            f"{inventory['explicit_package_count']} explicit; "
            f"{inventory['foreign_package_count']} foreign-to-sync-databases)"
        )
        print("Metadata only: no package or system changes were made.")
        return 0
    except (OSError, ValueError, subprocess.CalledProcessError, BACKUP.SafetyError) as exc:
        print(f"Refusing: package inventory was not saved: {exc}", file=sys.stderr)
        return 4


if __name__ == "__main__":
    raise SystemExit(main())
