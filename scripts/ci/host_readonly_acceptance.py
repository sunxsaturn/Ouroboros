#!/usr/bin/env python3
"""Non-destructive real-host acceptance for diagnostics and package inventory."""
from __future__ import annotations

import importlib.util
import json
import os
import platform
import pwd
import re
import stat
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIAGNOSTICS = ROOT / "scripts" / "maintenance" / "collect-diagnostics.py"
INVENTORY = ROOT / "scripts" / "maintenance" / "package-inventory.py"
INVENTORY_RELATIVE = Path(".local/share/arch-hyprland-desktop/inventories")
PACKAGE_FILENAME = re.compile(r"^pacman-\d{8}T\d{6}\.\d{6}Z\.json$")
MAX_DIAGNOSTICS_BYTES = 900 * 1024
MAX_INVENTORY_BYTES = 32 * 1024 * 1024
PACKAGE_NAME = re.compile(r"^[A-Za-z0-9@._+:-]+$")

SPEC = importlib.util.spec_from_file_location(
    "diagnostics_redactor", ROOT / "scripts" / "maintenance" / "redact-diagnostics.py"
)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Cannot load diagnostics redactor.")
REDACTOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(REDACTOR)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def validate_diagnostics(report: str) -> None:
    encoded = report.encode("utf-8", errors="replace")
    require(bool(report.strip()), "Diagnostics collector returned an empty report.")
    require(len(encoded) <= MAX_DIAGNOSTICS_BYTES, "Diagnostics report exceeded its size bound.")
    required = (
        "ARCH HYPRLAND DESKTOP — LOCAL DIAGNOSTICS",
        "===== Operating system =====",
        "===== Kernel =====",
        "===== Installed packages =====",
        "===== Failed system services =====",
        "Review this report before sharing.",
        "It is not uploaded or saved automatically.",
    )
    require(all(section in report for section in required), "Diagnostics report is missing a required section.")
    require(REDACTOR.redact(report) == report, "Diagnostics report still contains a redaction candidate.")


def safe_inventory_directory(home: Path) -> Path:
    directory = home / INVENTORY_RELATIVE
    current = home
    for part in INVENTORY_RELATIVE.parts:
        current = current / part
        require(not current.is_symlink(), "Inventory path contains a symlink.")
        if current.exists():
            require(current.is_dir(), "Inventory path contains a non-directory component.")
    return directory


def inventory_entries(home: Path) -> set[str]:
    directory = safe_inventory_directory(home)
    if not directory.exists():
        return set()
    return {entry.name for entry in directory.iterdir()}


def validate_inventory_file(path: Path, home: Path) -> dict:
    directory = safe_inventory_directory(home)
    require(path.parent == directory, "Inventory was not created in the expected private directory.")
    require(PACKAGE_FILENAME.fullmatch(path.name) is not None, "Inventory filename is not recognized.")
    require(directory.is_dir() and not directory.is_symlink(), "Inventory directory is missing or unsafe.")
    require(stat.S_IMODE(directory.stat().st_mode) == 0o700, "Inventory directory is not private (mode 0700).")

    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and not path.is_symlink(), "Inventory is not a regular file.")
    require(stat.S_IMODE(info.st_mode) == 0o600, "Inventory file is not private (mode 0600).")
    require(info.st_size <= MAX_INVENTORY_BYTES, "Inventory exceeded its size bound.")

    try:
        inventory = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise RuntimeError("Inventory JSON could not be read or parsed.") from None

    keys = {
        "format_version", "captured_at", "architecture", "source",
        "package_count", "explicit_package_count", "foreign_package_count", "packages",
    }
    require(isinstance(inventory, dict) and set(inventory) == keys, "Inventory schema is invalid.")
    require(type(inventory["format_version"]) is int and inventory["format_version"] == 1, "Inventory format version is unsupported.")
    require(inventory["source"] == "local-pacman-read-only-queries", "Inventory source is unexpected.")
    require(isinstance(inventory["architecture"], str) and 0 < len(inventory["architecture"]) <= 64, "Inventory architecture is invalid.")
    try:
        captured = datetime.fromisoformat(inventory["captured_at"])
    except (TypeError, ValueError):
        raise RuntimeError("Inventory timestamp is invalid.") from None
    require(captured.tzinfo is not None and captured.utcoffset() is not None, "Inventory timestamp lacks a timezone.")

    for key in ("package_count", "explicit_package_count", "foreign_package_count"):
        require(type(inventory[key]) is int and inventory[key] >= 0, "Inventory package counts are invalid.")
    packages = inventory["packages"]
    require(isinstance(packages, list), "Inventory package rows are invalid.")
    require(inventory["package_count"] == len(packages), "Inventory package count does not match its rows.")

    names: list[str] = []
    explicit_count = 0
    foreign_count = 0
    row_keys = {"name", "version", "install_reason", "foreign_to_sync_databases"}
    for package in packages:
        require(isinstance(package, dict) and set(package) == row_keys, "Inventory package row schema is invalid.")
        name, version = package["name"], package["version"]
        require(isinstance(name, str) and PACKAGE_NAME.fullmatch(name) is not None, "Inventory contains an invalid package name.")
        require(isinstance(version, str) and bool(version) and len(version) <= 256 and not any(ch.isspace() for ch in version), "Inventory contains an invalid package version.")
        require(package["install_reason"] in ("explicit", "dependency"), "Inventory install reason is invalid.")
        require(type(package["foreign_to_sync_databases"]) is bool, "Inventory foreign-package flag is invalid.")
        names.append(name)
        explicit_count += package["install_reason"] == "explicit"
        foreign_count += package["foreign_to_sync_databases"]

    require(names == sorted(set(names)), "Inventory package names are duplicated or unsorted.")
    require(inventory["explicit_package_count"] == explicit_count, "Inventory explicit-package count is inconsistent.")
    require(inventory["foreign_package_count"] == foreign_count, "Inventory foreign-package count is inconsistent.")
    return inventory


def run_script(script: Path, timeout: int) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(script)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
        shell=False,
        env=os.environ.copy(),
    )


def host_home() -> Path:
    require(os.geteuid() != 0, "Refusing to run as root.")
    home = Path(os.environ.get("HOME", ""))
    require(home.is_absolute() and Path.home() == home, "HOME does not match the executing user's home.")
    require(pwd.getpwuid(os.geteuid()).pw_dir == str(home), "HOME does not match the account database.")
    require(home != Path("/mnt/storage") and Path("/mnt/storage") not in home.parents, "Refusing a protected home location.")
    current = Path(home.anchor)
    for part in home.parts[1:]:
        current = current / part
        require(not current.is_symlink(), "Home path contains a symlink.")
    return home


def main() -> int:
    home = host_home()
    os_release = Path("/etc/os-release").read_text(encoding="utf-8")
    require(re.search(r"^ID=arch$", os_release, re.MULTILINE) is not None, "This acceptance requires the intended Arch Linux workstation.")

    diagnostics = run_script(DIAGNOSTICS, timeout=45)
    require(diagnostics.returncode == 0, "Diagnostics collector did not complete successfully.")
    validate_diagnostics(diagnostics.stdout)

    before = inventory_entries(home)
    inventory_result = run_script(INVENTORY, timeout=75)
    require(inventory_result.returncode == 0, "Package inventory command did not complete successfully.")
    require("Metadata only: no package or system changes were made." in inventory_result.stdout, "Package inventory did not confirm read-only behavior.")
    after = inventory_entries(home)
    created = after - before
    require(len(created) == 1, "Acceptance did not produce exactly one new inventory record.")
    filename = next(iter(created))
    path = safe_inventory_directory(home) / filename
    inventory = validate_inventory_file(path, home)

    print("PASS: allowlisted local diagnostics completed; report remained in memory.")
    print("PASS: diagnostic section, size and best-effort redaction checks.")
    print("PASS: read-only Pacman inventory completed and schema/counts verified.")
    print("PASS: inventory directory mode 0700 and inventory file mode 0600.")
    print(f"PASS: {inventory['package_count']} local package records validated; no package or system changes requested.")
    print("The private package inventory was retained locally; diagnostic output was not saved or uploaded.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
        print(f"HOST READ-ONLY ACCEPTANCE REFUSED: {exc}", file=sys.stderr)
        raise SystemExit(1)
