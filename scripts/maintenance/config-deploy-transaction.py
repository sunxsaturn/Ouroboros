#!/usr/bin/env python3
"""Transactional wrapper for the project's allowlisted Hyprland config deployment.

This transaction covers the user config deployment only. It does not roll back
pacman transactions, Flatpak changes, services, boot state, or system upgrades.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path


HERE = Path(__file__).resolve().parent
BACKUP_SCRIPT = HERE / "backup-recovery.py"
SPEC = importlib.util.spec_from_file_location("backup_recovery", BACKUP_SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Cannot load the backup/recovery module.")
BACKUP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BACKUP)

CONFIG_RELATIVE = Path(".config/hypr/hyprland.lua")
SOURCE_RELATIVE = Path("config/hyprland/hyprland.lua")


def transaction_directory(home: Path) -> Path:
    path = BACKUP.ensure_inside_home(
        home / ".local/share/arch-hyprland-desktop/transactions", home
    )
    BACKUP.reject_symlink_components(path, home)
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    BACKUP.reject_symlink_components(path, home)
    if path.is_symlink() or not path.is_dir():
        raise BACKUP.SafetyError("Transaction log path is not a safe directory.")
    # Transaction records can disclose recovery locations and deployment state.
    # Enforce private permissions even when the directory already existed.
    os.chmod(path, 0o700)
    return path


def write_record(directory: Path, record: dict) -> Path:
    target = directory / f"{record['transaction_id']}.json"
    fd, temporary = tempfile.mkstemp(prefix=".transaction-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(record, stream, indent=2, sort_keys=True)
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


def execute_transaction(project_root: Path, apply: bool = False) -> int:
    home = BACKUP.home_dir()
    config_home = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config")).expanduser()
    if not config_home.is_absolute():
        raise BACKUP.SafetyError("XDG_CONFIG_HOME must be absolute.")
    if config_home.absolute() != (home / ".config").absolute():
        raise BACKUP.SafetyError(
            "Transactional deployment currently supports only the default ~/.config path."
        )

    destination = BACKUP.ensure_inside_home(home / CONFIG_RELATIVE, home)
    BACKUP.reject_symlink_components(destination, home)
    if destination.exists() and (destination.is_symlink() or not destination.is_file()):
        raise BACKUP.SafetyError("Existing Hyprland config is not a regular file.")

    deploy_script = project_root / "scripts/install/deploy-hyprland-config.sh"
    source = project_root / SOURCE_RELATIVE
    if not deploy_script.is_file() or not source.is_file():
        raise BACKUP.SafetyError("Config deployment source or script is missing.")

    print("PLAN ONLY — transactional deployment of ~/.config/hypr/hyprland.lua.")
    print("An existing config will be snapshotted before deployment.")
    print("A failed deployment will restore the snapshot; package/system changes are outside this transaction.")
    if not apply:
        return 0

    directory = transaction_directory(home)
    snapshot = BACKUP.create_snapshot() if destination.exists() else None
    transaction_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    record = {
        "transaction_id": transaction_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "scope": "hyprland-user-config-deployment",
        "target": CONFIG_RELATIVE.as_posix(),
        "snapshot": str(snapshot.relative_to(home)) if snapshot else None,
        "status": "prepared",
    }
    record_path = write_record(directory, record)

    try:
        result = subprocess.run(
            ["bash", str(deploy_script), "--apply"],
            cwd=project_root,
            check=False,
        )
    except OSError as exc:
        # Popen could not start the deployment process. No deployment command
        # ran, so the pre-existing configuration remains the authoritative copy.
        record["status"] = "not_started"
        record["launch_error"] = type(exc).__name__
        record["finished_at"] = datetime.now(timezone.utc).isoformat()
        write_record(directory, record)
        print(
            f"Deployment did not start; configuration was not changed: {record_path.name}",
            file=sys.stderr,
        )
        return 4

    if result.returncode == 0:
        record["status"] = "committed"
        record["finished_at"] = datetime.now(timezone.utc).isoformat()
        write_record(directory, record)
        print(f"Transaction committed: {record_path.name}")
        return 0

    try:
        if snapshot is not None:
            BACKUP.restore_snapshot(snapshot, apply=True)
        elif destination.exists():
            if destination.is_symlink() or not destination.is_file():
                raise BACKUP.SafetyError("Unexpected destination type after failed deployment.")
            if destination.read_bytes() != source.read_bytes():
                raise BACKUP.SafetyError("Cannot safely identify newly deployed config for cleanup.")
            destination.unlink()
            BACKUP.fsync_directory(destination.parent)
        record["status"] = "rolled_back"
    except Exception as exc:
        record["status"] = "rollback_failed"
        record["rollback_error"] = type(exc).__name__
        record["finished_at"] = datetime.now(timezone.utc).isoformat()
        write_record(directory, record)
        raise BACKUP.SafetyError(
            "Config deployment failed and rollback could not be confirmed; inspect the transaction record."
        ) from exc

    record["deploy_exit_code"] = result.returncode
    record["finished_at"] = datetime.now(timezone.utc).isoformat()
    write_record(directory, record)
    print(f"Deployment failed; config rollback completed: {record_path.name}", file=sys.stderr)
    return result.returncode or 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="perform the config deployment transaction")
    args = parser.parse_args()
    if os.geteuid() == 0:
        print("Refusing: run as the normal desktop user, never with sudo.", file=sys.stderr)
        return 3
    try:
        root = Path(__file__).resolve().parents[2]
        return execute_transaction(root, apply=args.apply)
    except (OSError, ValueError, BACKUP.SafetyError) as exc:
        print(f"Refusing: {exc}", file=sys.stderr)
        return 4


if __name__ == "__main__":
    raise SystemExit(main())
