#!/usr/bin/env python3
"""One-pass, read-only M3 acceptance for the active Arch desktop user.

Reuses the existing private snapshot and package inventory. Diagnostic and
current Pacman output remain in memory. Restore and deployment are plan-only.
No package, service, mount, boot, or live-config changes are performed.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import pwd
import re
import stat
import subprocess
from datetime import datetime
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
BACKUP_SCRIPT = ROOT / "scripts/maintenance/backup-recovery.py"
DIAGNOSTICS_SCRIPT = ROOT / "scripts/maintenance/collect-diagnostics.py"
INVENTORY_SCRIPT = ROOT / "scripts/maintenance/package-inventory.py"
PROJECT_TRANSACTION_SCRIPT = ROOT / "scripts/maintenance/project-update-transaction.py"
CONFIG_TRANSACTION_SCRIPT = ROOT / "scripts/maintenance/config-deploy-transaction.py"

BACKUPS_RELATIVE = Path(".local/share/arch-hyprland-desktop/backups")
INVENTORIES_RELATIVE = Path(".local/share/arch-hyprland-desktop/inventories")
PROJECT_TRANSACTIONS_RELATIVE = Path(".local/share/arch-hyprland-desktop/project-transactions")
CONFIG_TRANSACTIONS_RELATIVE = Path(".local/share/arch-hyprland-desktop/transactions")
CONFIG_RELATIVE = Path(".config/hypr/hyprland.lua")

INVENTORY_NAME = re.compile(r"^pacman-\d{8}T\d{6}\.\d{6}Z\.json$")
PACKAGE_NAME = re.compile(r"^[A-Za-z0-9@._+:-]+$")
MAX_DIAGNOSTICS_BYTES = 900 * 1024
MAX_INVENTORY_BYTES = 32 * 1024 * 1024


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("A required read-only maintenance module is unavailable.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


REDACTOR = load_module("m3_acceptance_redactor", ROOT / "scripts/maintenance/redact-diagnostics.py")
PACKAGES = load_module("m3_acceptance_packages", INVENTORY_SCRIPT)


def validate_diagnostics(report: str) -> None:
    encoded = report.encode("utf-8", errors="replace")
    required = (
        "ARCH HYPRLAND DESKTOP — LOCAL DIAGNOSTICS",
        "===== Operating system =====",
        "===== Kernel =====",
        "===== Installed packages =====",
        "===== Failed system services =====",
        "Review this report before sharing.",
        "It is not uploaded or saved automatically.",
    )
    require(bool(report.strip()), "The diagnostics report was empty.")
    require(len(encoded) <= MAX_DIAGNOSTICS_BYTES, "The diagnostics report exceeded its size limit.")
    require(all(section in report for section in required), "A required diagnostics section was missing.")
    require(REDACTOR.redact(report) == report, "The diagnostics report retained a redaction candidate.")


def validate_inventory(inventory: dict) -> None:
    expected = {
        "format_version", "captured_at", "architecture", "source",
        "package_count", "explicit_package_count", "foreign_package_count", "packages",
    }
    require(isinstance(inventory, dict) and set(inventory) == expected, "The package inventory schema was invalid.")
    require(type(inventory["format_version"]) is int and inventory["format_version"] == 1, "The package inventory format was unsupported.")
    require(inventory["source"] == "local-pacman-read-only-queries", "The package inventory source was unexpected.")
    require(isinstance(inventory["architecture"], str) and 0 < len(inventory["architecture"]) <= 64, "The package inventory architecture was invalid.")
    require(isinstance(inventory["captured_at"], str), "The package inventory timestamp was invalid.")
    try:
        captured = datetime.fromisoformat(inventory["captured_at"])
    except ValueError:
        raise RuntimeError("The package inventory timestamp was invalid.") from None
    require(captured.tzinfo is not None and captured.utcoffset() is not None, "The package inventory timestamp lacks a timezone.")
    require(type(inventory["package_count"]) is int and inventory["package_count"] > 0, "The installed-package count was invalid.")
    require(type(inventory["explicit_package_count"]) is int and inventory["explicit_package_count"] >= 0, "The explicit-package count was invalid.")
    require(type(inventory["foreign_package_count"]) is int and inventory["foreign_package_count"] >= 0, "The foreign-package count was invalid.")
    packages = inventory["packages"]
    require(isinstance(packages, list) and len(packages) == inventory["package_count"], "Package rows did not match the inventory count.")

    names = []
    explicit = 0
    foreign = 0
    row_keys = {"name", "version", "install_reason", "foreign_to_sync_databases"}
    for row in packages:
        require(isinstance(row, dict) and set(row) == row_keys, "A package inventory row has an invalid schema.")
        name, version = row["name"], row["version"]
        require(isinstance(name, str) and PACKAGE_NAME.fullmatch(name) is not None, "A package name is invalid.")
        require(isinstance(version, str) and 0 < len(version) <= 256 and not any(char.isspace() for char in version), "A package version is invalid.")
        require(row["install_reason"] in ("explicit", "dependency"), "A package install reason is invalid.")
        require(type(row["foreign_to_sync_databases"]) is bool, "A foreign-package marker is invalid.")
        names.append(name)
        explicit += row["install_reason"] == "explicit"
        foreign += row["foreign_to_sync_databases"]

    require(names == sorted(set(names)), "Package names were duplicated or unsorted.")
    require(explicit == inventory["explicit_package_count"], "The explicit-package count was inconsistent.")
    require(foreign == inventory["foreign_package_count"], "The foreign-package count was inconsistent.")


def safe_path(home: Path, relative: Path, required: bool = True) -> Path | None:
    require(not relative.is_absolute() and all(part not in ("", ".", "..") for part in relative.parts), "A local acceptance path was invalid.")
    current = home
    for index, part in enumerate(relative.parts):
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            if required:
                raise RuntimeError("A required local M3 artifact was missing.") from None
            return None
        require(not stat.S_ISLNK(info.st_mode), "A local M3 artifact path contains a symlink.")
        if index < len(relative.parts) - 1:
            require(stat.S_ISDIR(info.st_mode), "A local M3 artifact path contains a non-directory component.")
    return current


def read_private_regular(path: Path, expected_mode: int, maximum_bytes: int) -> tuple[bytes, os.stat_result]:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(path, flags)
    except OSError:
        raise RuntimeError("A private M3 artifact could not be opened safely.") from None
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode), "A private M3 artifact was not a regular file.")
        require(info.st_uid == os.geteuid(), "A private M3 artifact had an unexpected owner.")
        require(stat.S_IMODE(info.st_mode) == expected_mode, "A private M3 artifact had unsafe permissions.")
        require(0 <= info.st_size <= maximum_bytes, "A private M3 artifact exceeded its size limit.")
        chunks = []
        remaining = maximum_bytes + 1
        while remaining:
            chunk = os.read(fd, min(1024 * 1024, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        content = b"".join(chunks)
        require(len(content) <= maximum_bytes, "A private M3 artifact exceeded its size limit while reading.")
        after = os.fstat(fd)
        fields = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns")
        require(all(getattr(info, field) == getattr(after, field) for field in fields), "A private M3 artifact changed while being read.")
        return content, after
    finally:
        os.close(fd)


def validate_retained_inventory(home: Path) -> int:
    directory = safe_path(home, INVENTORIES_RELATIVE)
    require(directory is not None and directory.is_dir(), "The retained package inventory directory was unavailable.")
    require(directory.stat().st_uid == os.geteuid(), "The inventory directory owner was unexpected.")
    require(stat.S_IMODE(directory.stat().st_mode) == 0o700, "The inventory directory was not private (0700).")
    candidates = []
    for entry in directory.iterdir():
        info = entry.lstat()
        require(not stat.S_ISLNK(info.st_mode), "The inventory directory contained a symlink.")
        if INVENTORY_NAME.fullmatch(entry.name):
            require(stat.S_ISREG(info.st_mode), "A retained inventory was not a regular file.")
            candidates.append((info.st_mtime_ns, entry))
    require(bool(candidates), "No previously retained package inventory was found.")
    _stamp, selected = max(candidates, key=lambda item: (item[0], item[1].name))
    payload, _info = read_private_regular(selected, 0o600, MAX_INVENTORY_BYTES)
    try:
        saved = json.loads(payload.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        raise RuntimeError("The retained package inventory could not be parsed.") from None
    validate_inventory(saved)
    return saved["package_count"]


def directory_fingerprint(path: Path) -> tuple | None:
    try:
        root_info = path.lstat()
    except FileNotFoundError:
        return None
    require(stat.S_ISDIR(root_info.st_mode), "An M3 artifact directory became unsafe.")
    require(root_info.st_uid == os.geteuid(), "An M3 artifact directory has an unexpected owner.")
    require(stat.S_IMODE(root_info.st_mode) == 0o700, "An M3 artifact directory is not private (0700).")
    entries = []
    for entry in sorted(path.iterdir(), key=lambda item: item.name):
        info = entry.lstat()
        require(not stat.S_ISLNK(info.st_mode), "An M3 artifact directory contains a symlink.")
        require(info.st_uid == os.geteuid(), "An M3 artifact has an unexpected owner.")
        base = (
            entry.name, stat.S_IFMT(info.st_mode), stat.S_IMODE(info.st_mode),
            info.st_uid, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns,
        )
        if stat.S_ISREG(info.st_mode):
            require(stat.S_IMODE(info.st_mode) == 0o600, "An M3 artifact file is not private (0600).")
            content, _ = read_private_regular(entry, 0o600, MAX_INVENTORY_BYTES)
            entries.append(base + (hashlib.sha256(content).hexdigest(),))
        elif stat.S_ISDIR(info.st_mode):
            require(stat.S_IMODE(info.st_mode) == 0o700, "A nested M3 artifact directory is not private (0700).")
            entries.append(base)
        else:
            raise RuntimeError("An unexpected object exists in an M3 artifact directory.")
    root = (
        root_info.st_dev, root_info.st_ino, stat.S_IMODE(root_info.st_mode),
        root_info.st_uid, root_info.st_mtime_ns, root_info.st_ctime_ns,
    )
    return root + (tuple(entries),)

def run_read_only(script: Path, *arguments: str, timeout: int = 45) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [sys.executable, str(script), *arguments],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
        shell=False,
        env=env,
    )


def config_fingerprint(path: Path) -> tuple:
    content, info = read_private_regular(path, stat.S_IMODE(path.stat().st_mode), 8 * 1024 * 1024)
    return (
        hashlib.sha256(content).hexdigest(),
        info.st_dev, info.st_ino, info.st_size,
        stat.S_IMODE(info.st_mode), info.st_mtime_ns, info.st_ctime_ns,
    )


def validate_host_identity() -> Path:
    require(os.geteuid() != 0, "Run this acceptance as the normal desktop user, never with sudo.")
    home = Path(os.environ.get("HOME", ""))
    require(home.is_absolute() and Path.home() == home, "HOME did not match the executing user's home.")
    require(pwd.getpwuid(os.geteuid()).pw_dir == str(home), "HOME did not match the account database.")
    require(home != Path("/mnt/storage") and Path("/mnt/storage") not in home.parents, "Refusing a protected home location.")
    current = Path(home.anchor)
    for part in home.parts[1:]:
        current = current / part
        require(not current.is_symlink(), "The home path contains a symlink.")
    os_release = Path("/etc/os-release").read_text(encoding="utf-8")
    require(re.search(r"^ID=arch$", os_release, re.MULTILINE) is not None, "This acceptance requires the intended Arch Linux workstation.")
    return home


def main() -> int:
    home = validate_host_identity()
    config = safe_path(home, CONFIG_RELATIVE)
    require(config is not None and config.is_file(), "The allowlisted Hyprland Lua config was unavailable.")
    config_info = config.lstat()
    require(stat.S_ISREG(config_info.st_mode), "The allowlisted Hyprland Lua config was not a regular file.")
    require(stat.S_IMODE(config_info.st_mode) in (0o600, 0o640, 0o644), "The active Hyprland config has an unsupported permission mode.")

    backup_root = safe_path(home, BACKUPS_RELATIVE)
    inventory_root = safe_path(home, INVENTORIES_RELATIVE)
    require(backup_root is not None and backup_root.is_dir(), "The retained snapshot directory was unavailable.")
    require(stat.S_IMODE(backup_root.stat().st_mode) == 0o700, "The backup root was not private (0700).")

    snapshots = []
    for candidate in backup_root.iterdir():
        info = candidate.lstat()
        require(not stat.S_ISLNK(info.st_mode), "The backup root contains a symlink.")
        if candidate.name.startswith("snapshot-"):
            require(stat.S_ISDIR(info.st_mode), "A retained snapshot was not a directory.")
            snapshots.append((info.st_mtime_ns, candidate))
    require(bool(snapshots), "No previously retained safety snapshot was found.")
    _stamp, snapshot = max(snapshots, key=lambda item: (item[0], item[1].name))
    require(stat.S_IMODE(snapshot.stat().st_mode) == 0o700, "The retained snapshot directory was not private (0700).")
    files_dir = safe_path(home, snapshot.relative_to(home) / "files")
    manifest = safe_path(home, snapshot.relative_to(home) / "manifest.json")
    payload = safe_path(home, snapshot.relative_to(home) / "files" / CONFIG_RELATIVE)
    require(files_dir is not None and files_dir.is_dir(), "The retained snapshot payload directory was unavailable.")
    require(stat.S_IMODE(files_dir.stat().st_mode) == 0o700, "The snapshot payload directory was not private (0700).")
    require(manifest is not None and payload is not None, "The retained snapshot manifest or payload was unavailable.")
    read_private_regular(manifest, 0o600, 1024 * 1024)
    read_private_regular(payload, 0o600, 64 * 1024 * 1024)

    inventory_count = validate_retained_inventory(home)
    current_inventory = PACKAGES.collect_inventory()
    validate_inventory(current_inventory)

    diagnostics = run_read_only(DIAGNOSTICS_SCRIPT, timeout=45)
    require(diagnostics.returncode == 0, "The allowlisted diagnostics collector did not complete successfully.")
    validate_diagnostics(diagnostics.stdout)

    initial_config = config_fingerprint(config)
    tracked_dirs = {
        "backups": backup_root,
        "inventories": inventory_root,
        "project_transactions": home / PROJECT_TRANSACTIONS_RELATIVE,
        "config_transactions": home / CONFIG_TRANSACTIONS_RELATIVE,
    }
    initial_dirs = {name: directory_fingerprint(path) for name, path in tracked_dirs.items()}

    status = run_read_only(BACKUP_SCRIPT, "status")
    require(status.returncode == 0 and "No pending restore transaction." in status.stdout, "A pending restore transaction exists or status inspection failed.")

    verified = run_read_only(BACKUP_SCRIPT, "verify", str(snapshot))
    require(verified.returncode == 0 and "PASS: 1 allowlisted file(s) verified." in verified.stdout, "The retained safety snapshot did not verify.")

    restore_plan = run_read_only(BACKUP_SCRIPT, "restore", str(snapshot))
    require(
        restore_plan.returncode == 0
        and "PLAN ONLY: .config/hypr/hyprland.lua" in restore_plan.stdout
        and "No files changed." in restore_plan.stdout,
        "The restore command did not remain plan-only.",
    )

    project_status = run_read_only(PROJECT_TRANSACTION_SCRIPT, "--status")
    require(project_status.returncode == 0, "An incomplete project-update transaction exists or status inspection failed.")

    project_plan = run_read_only(PROJECT_TRANSACTION_SCRIPT, "--profile", "desktop")
    require(project_plan.returncode == 0 and "PLAN ONLY" in project_plan.stdout, "The project-update plan-only path failed.")

    config_plan = run_read_only(CONFIG_TRANSACTION_SCRIPT)
    require(config_plan.returncode == 0 and "PLAN ONLY" in config_plan.stdout, "The Hyprland config transaction dry-run failed.")

    final_status = run_read_only(BACKUP_SCRIPT, "status")
    require(final_status.returncode == 0 and "No pending restore transaction." in final_status.stdout, "A restore journal appeared during read-only acceptance.")

    require(config_fingerprint(config) == initial_config, "The active Hyprland config changed during read-only acceptance.")
    for name, path in tracked_dirs.items():
        require(directory_fingerprint(path) == initial_dirs[name], f"An inspected local {name} artifact changed during acceptance.")

    print("PASS: retained private Hyprland snapshot and checksum verified; restore stayed plan-only.")
    print("PASS: live Hyprland config bytes, inode, permissions and timestamps remained unchanged.")
    print("PASS: existing package inventory remains private and schema-valid.")
    print(f"PASS: current read-only Pacman inventory validated in memory ({current_inventory['package_count']} packages).")
    print("PASS: diagnostics report remained in memory and passed best-effort redaction checks.")
    print("PASS: restore status, project-update status, project-update dry-run and config-deployment dry-run.")
    print("PASS: inspected backup, inventory and transaction artifacts remained unchanged.")
    print("No package, service, mount, boot, or live configuration changes were performed.")
    print("No new snapshot, package inventory, or project-update journal was created.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(f"M3 HOST ACCEPTANCE REFUSED: {exc}", file=sys.stderr)
        raise SystemExit(1)
