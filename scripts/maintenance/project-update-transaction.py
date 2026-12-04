#!/usr/bin/env python3
"""Journal a project installation/update without claiming whole-system rollback.

The journal is private local metadata. Package, Flatpak, service and mount
changes are not automatically reversible. The allowlisted Hyprland config
deployment is deliberately the final stage and uses its own tested snapshot
and rollback transaction.
"""
from __future__ import annotations

import argparse
import fcntl
import importlib.util
import json
import os
import re
import secrets
import stat
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

HERE = Path(__file__).resolve().parent


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Cannot load a required maintenance module.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


BACKUP = load_module("project_update_backup", HERE / "backup-recovery.py")
PACKAGES = load_module("project_update_packages", HERE / "package-inventory.py")

TRANSACTION_RELATIVE = Path(".local/share/arch-hyprland-desktop/project-transactions")
LOCK_FILENAME = ".project-update.lock"
PROFILE_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
STEP_NAMES = (
    "application_preflight",
    "pre_change_package_inventory",
    "sudo_authorization",
    "base_system_upgrade",
    "application_installation",
    "wake_on_lan_configuration",
    "allowlisted_mount_configuration",
    "core_services_configuration",
    "hyprland_config_deployment",
)
SYSTEM_CHANGE_STEPS = frozenset({
    "base_system_upgrade",
    "application_installation",
    "wake_on_lan_configuration",
    "allowlisted_mount_configuration",
    "core_services_configuration",
    "hyprland_config_deployment",
})
DISPLAY_STEP_NAMES = {
    # Keep the journal identifier stable for existing records; only the user-facing
    # label changes to match the universal data-volume discovery policy.
    "allowlisted_mount_configuration": "data_volume_mount_configuration",
}


def display_step_name(name: str) -> str:
    return DISPLAY_STEP_NAMES.get(name, name)


ALLOWED_STATUSES = {"prepared", "in_progress", "completed", "failed", "partial_failure"}


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def transaction_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")


def open_transaction_directory(home: Path, create: bool) -> int | None:
    """Open the private transaction directory through no-follow dir descriptors."""
    nofollow = getattr(os, "O_NOFOLLOW", None)
    directory_flag = getattr(os, "O_DIRECTORY", None)
    if nofollow is None or directory_flag is None or os.open not in os.supports_dir_fd:
        raise BACKUP.SafetyError("Safe descriptor-relative transaction storage is unavailable.")

    relative = TRANSACTION_RELATIVE
    if relative.is_absolute() or not relative.parts or any(part in {"", ".", ".."} for part in relative.parts):
        raise BACKUP.SafetyError("Transaction directory path is invalid.")

    dir_flags = os.O_RDONLY | directory_flag | nofollow | getattr(os, "O_CLOEXEC", 0)
    current_fd = -1
    try:
        current_fd = os.open(home, dir_flags)
        for index, component in enumerate(relative.parts):
            final = index == len(relative.parts) - 1
            try:
                next_fd = os.open(component, dir_flags, dir_fd=current_fd)
            except FileNotFoundError:
                if not create:
                    os.close(current_fd)
                    current_fd = -1
                    return None
                os.mkdir(component, mode=0o700, dir_fd=current_fd)
                os.fsync(current_fd)
                next_fd = os.open(component, dir_flags, dir_fd=current_fd)

            info = os.fstat(next_fd)
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
                os.close(next_fd)
                raise BACKUP.SafetyError("Transaction storage contains an unsafe directory.")
            if final:
                if create:
                    os.fchmod(next_fd, 0o700)
                elif stat.S_IMODE(info.st_mode) != 0o700:
                    os.close(next_fd)
                    raise BACKUP.SafetyError("Transaction directory permissions are not private.")
            os.close(current_fd)
            current_fd = next_fd
        result_fd = current_fd
        current_fd = -1
        return result_fd
    except OSError as exc:
        raise BACKUP.SafetyError("Transaction directory path changed or became unsafe.") from exc
    finally:
        if current_fd >= 0:
            os.close(current_fd)


def _existing_record_is_safe(directory_fd: int, filename: str) -> None:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(filename, flags, dir_fd=directory_fd)
    except FileNotFoundError:
        return
    except OSError as exc:
        raise BACKUP.SafetyError("Existing transaction record is not safe to replace.") from exc
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o600
            or info.st_size > 512 * 1024
        ):
            raise BACKUP.SafetyError("Existing transaction record is not a private regular file.")
    finally:
        os.close(fd)



def acquire_transaction_lock(directory_fd: int) -> int:
    """Hold an advisory exclusive lock so two installers cannot overlap."""
    flags = (
        os.O_RDWR
        | os.O_CREAT
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0)
    )
    try:
        fd = os.open(LOCK_FILENAME, flags, 0o600, dir_fd=directory_fd)
    except OSError as exc:
        raise BACKUP.SafetyError("Project-update lock file is unsafe or unavailable.") from exc
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
            raise BACKUP.SafetyError("Project-update lock must be an owner-owned regular file.")
        os.fchmod(fd, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise BACKUP.SafetyError(
                "Another project update is already running; inspect status and retry after it exits."
            ) from exc
        return fd
    except Exception:
        os.close(fd)
        raise


def write_record(directory_fd: int, record: dict) -> None:
    """Atomically replace one private journal record through a pinned directory fd."""
    filename = f"project-{record['transaction_id']}.json"
    _existing_record_is_safe(directory_fd, filename)
    temporary = f".project-update-{secrets.token_hex(12)}.tmp"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    fd = os.open(temporary, flags, 0o600, dir_fd=directory_fd)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(record, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(
            temporary,
            filename,
            src_dir_fd=directory_fd,
            dst_dir_fd=directory_fd,
        )
        os.fsync(directory_fd)
    except Exception:
        try:
            os.unlink(temporary, dir_fd=directory_fd)
        except FileNotFoundError:
            pass
        raise


def capture_prechange_inventory() -> dict:
    inventory = PACKAGES.collect_inventory()
    path = PACKAGES.write_inventory(inventory)
    return {"record": path.name, "package_count": int(inventory["package_count"])}


def command_plan(project_root: Path) -> list[tuple[str, list[str]]]:
    py = sys.executable
    return [
        (
            "application_preflight",
            [py, str(project_root / "scripts/install/install_applications.py"),
             "--dry-run", "--flatpak-will-be-installed"],
        ),
        ("sudo_authorization", ["sudo", "-v"]),
        ("base_system_upgrade", ["sudo", "bash", str(project_root / "scripts/install/install-base.sh"), "--apply"]),
        (
            "application_installation",
            [py, str(project_root / "scripts/install/install_applications.py"),
             "--apply", "--yes", "--flatpak-will-be-installed"],
        ),
        ("wake_on_lan_configuration", ["sudo", "bash", str(project_root / "scripts/install/enable-wol.sh"), "--apply"]),
        ("allowlisted_mount_configuration", ["sudo", "bash", str(project_root / "scripts/install/mount-data-disks.sh"), "--apply"]),
        ("core_services_configuration", ["sudo", "bash", str(project_root / "scripts/install/enable-core-services.sh"), "--apply"]),
        (
            "hyprland_config_deployment",
            [py, str(project_root / "scripts/maintenance/config-deploy-transaction.py"), "--apply"],
        ),
    ]


def validate_inputs(project_root: Path) -> None:
    required = (
        "scripts/install/install_applications.py",
        "scripts/install/install-base.sh",
        "scripts/install/enable-wol.sh",
        "scripts/install/mount-data-disks.sh",
        "scripts/install/enable-core-services.sh",
        "scripts/maintenance/config-deploy-transaction.py",
    )
    for relative in required:
        path = project_root / relative
        if not path.is_file() or path.is_symlink():
            raise BACKUP.SafetyError("A required project-update component is missing or unsafe.")


def new_record() -> dict:
    identifier = transaction_id()
    return {
        "format_version": 1,
        "transaction_id": identifier,
        "created_at": now_utc(),
        "updated_at": now_utc(),
        "profile": "desktop",
        "status": "prepared",
        "package_inventory": None,
        "partial_changes_possible": False,
        "steps": [
            {"name": name, "status": "pending"}
            for name in STEP_NAMES
        ],
        "rollback_policy": {
            "config_scope": (
                "The Hyprland Lua config is deployed last through its dedicated "
                "snapshot-and-rollback transaction."
            ),
            "not_automatically_rolled_back": [
                "Pacman system upgrades and package changes",
                "Flatpak changes",
                "systemd service configuration",
                "data-volume mount configuration",
            ],
        },
    }


def print_plan() -> None:
    print("PLAN ONLY — no package, service, mount or configuration changes will be made.")
    print("Application set: complete workstation (fixed).")
    print("A private pre-change Pacman inventory and a durable phase journal will be retained.")
    print("Hyprland config deployment is the final stage and uses its dedicated rollback transaction.")
    print("Package, Flatpak, service and data-volume mount changes are not automatically rolled back.")
    plan = command_plan(Path("."))
    print(f"  1. {plan[0][0]}")
    print("  2. pre_change_package_inventory")
    for index, (name, _command) in enumerate(plan[1:], start=3):
        print(f"  {index}. {display_step_name(name)}")


def execute_transaction(
    project_root: Path,
    apply: bool = False,
    runner: Callable | None = None,
    inventory_capture: Callable | None = None,
) -> int:
    validate_inputs(project_root)
    if not apply:
        print_plan()
        return 0

    home = BACKUP.home_dir()
    directory_fd = open_transaction_directory(home, create=True)
    if directory_fd is None:
        raise BACKUP.SafetyError("Could not open private transaction storage.")
    lock_fd = None
    try:
        lock_fd = acquire_transaction_lock(directory_fd)
        record = new_record()
        write_record(directory_fd, record)
        print(f"Project transaction {record['transaction_id']} started.")

        plan = command_plan(project_root)
        capture = inventory_capture or capture_prechange_inventory

        steps = record["steps"]
        steps[0]["status"] = "running"
        steps[0]["started_at"] = now_utc()
        record["status"] = "in_progress"
        record["updated_at"] = now_utc()
        write_record(directory_fd, record)
        print("Running stage: application_preflight")
        try:
            result = (runner or subprocess.run)(plan[0][1], cwd=project_root, check=False)
            code = int(result.returncode)
        except Exception as exc:
            steps[0]["status"] = "failed"
            steps[0]["error_type"] = type(exc).__name__
            steps[0]["finished_at"] = now_utc()
            record["status"] = "failed"
            record["updated_at"] = now_utc()
            write_record(directory_fd, record)
            print("Project transaction stopped: application preflight could not complete.", file=sys.stderr)
            return 4
        if code != 0:
            steps[0]["status"] = "failed"
            steps[0]["exit_code"] = code
            steps[0]["finished_at"] = now_utc()
            record["status"] = "failed"
            record["updated_at"] = now_utc()
            write_record(directory_fd, record)
            print("Project transaction stopped: application preflight failed; no system-change stage ran.", file=sys.stderr)
            return code or 1
        steps[0]["status"] = "completed"
        steps[0]["exit_code"] = 0
        steps[0]["finished_at"] = now_utc()
        record["updated_at"] = now_utc()
        write_record(directory_fd, record)

        steps[1]["status"] = "running"
        steps[1]["started_at"] = now_utc()
        record["updated_at"] = now_utc()
        write_record(directory_fd, record)
        print("Running stage: pre_change_package_inventory")
        try:
            inventory = capture()
            if (
                not isinstance(inventory, dict)
                or not isinstance(inventory.get("record"), str)
                or not re.fullmatch(r"pacman-[A-Za-z0-9T.-]+\.json", inventory["record"])
                or not isinstance(inventory.get("package_count"), int)
                or inventory["package_count"] < 0
            ):
                raise BACKUP.SafetyError("Pre-change package inventory result is invalid.")
            record["package_inventory"] = inventory
        except Exception as exc:
            steps[1]["status"] = "failed"
            steps[1]["error_type"] = type(exc).__name__
            steps[1]["finished_at"] = now_utc()
            record["status"] = "failed"
            record["updated_at"] = now_utc()
            write_record(directory_fd, record)
            print("Project transaction stopped: pre-change package inventory failed; no system-change stage ran.", file=sys.stderr)
            return 4
        steps[1]["status"] = "completed"
        steps[1]["finished_at"] = now_utc()
        record["updated_at"] = now_utc()
        write_record(directory_fd, record)

        remaining_steps = record["steps"][2:]
        remaining_plan = plan[1:]
        for step, (name, command) in zip(remaining_steps, remaining_plan, strict=True):
            step["status"] = "running"
            step["started_at"] = now_utc()
            record["updated_at"] = now_utc()
            if name in SYSTEM_CHANGE_STEPS:
                record["partial_changes_possible"] = True
            write_record(directory_fd, record)
            print(f"Running stage: {display_step_name(name)}")
            try:
                result = (runner or subprocess.run)(command, cwd=project_root, check=False)
                code = int(result.returncode)
            except Exception as exc:
                step["status"] = "failed"
                step["error_type"] = type(exc).__name__
                step["finished_at"] = now_utc()
                record["status"] = "partial_failure" if record["partial_changes_possible"] else "failed"
                record["updated_at"] = now_utc()
                write_record(directory_fd, record)
                print(
                    f"Project transaction stopped at {display_step_name(name)}; inspect the private journal. "
                    "Earlier system changes may remain and are not automatically rolled back.",
                    file=sys.stderr,
                )
                return 4

            if code != 0:
                step["status"] = "failed"
                step["exit_code"] = code
                step["finished_at"] = now_utc()
                record["status"] = "partial_failure" if record["partial_changes_possible"] else "failed"
                record["updated_at"] = now_utc()
                write_record(directory_fd, record)
                print(
                    f"Project transaction stopped at {name}; inspect the private journal. "
                    "Earlier system changes may remain and are not automatically rolled back.",
                    file=sys.stderr,
                )
                return code or 1

            step["status"] = "completed"
            step["exit_code"] = 0
            step["finished_at"] = now_utc()
            record["updated_at"] = now_utc()
            write_record(directory_fd, record)

        record["status"] = "completed"
        record["finished_at"] = now_utc()
        record["updated_at"] = now_utc()
        write_record(directory_fd, record)
        print("Project transaction completed. The journal and pre-change package inventory were retained privately.")
        print("No reboot was initiated.")
        return 0
    finally:
        if lock_fd is not None:
            os.close(lock_fd)
        os.close(directory_fd)


def unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON object key.")
        result[key] = value
    return result


def read_record(directory_fd: int, filename: str) -> dict:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(filename, flags, dir_fd=directory_fd)
    except OSError as exc:
        raise BACKUP.SafetyError("A transaction record could not be opened safely.") from exc
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o600
            or info.st_size > 512 * 1024
        ):
            raise BACKUP.SafetyError("A transaction record is not a bounded private regular file.")
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            fd = -1
            content = stream.read(512 * 1024 + 1)
        if len(content.encode("utf-8")) > 512 * 1024:
            raise BACKUP.SafetyError("A transaction record exceeds the size limit.")
        record = json.loads(content, object_pairs_hook=unique_json_object)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        raise BACKUP.SafetyError("A transaction record is invalid or unreadable.") from exc
    finally:
        if fd >= 0:
            os.close(fd)

    if (
        not isinstance(record, dict)
        or record.get("format_version") != 1
        or record.get("status") not in ALLOWED_STATUSES
        or not isinstance(record.get("transaction_id"), str)
        or filename != f"project-{record['transaction_id']}.json"
        or PROFILE_PATTERN.fullmatch(str(record.get("profile", ""))) is None
        or not isinstance(record.get("steps"), list)
        or [step.get("name") for step in record["steps"] if isinstance(step, dict)] != list(STEP_NAMES)
        or any(not isinstance(step, dict) or step.get("status") not in {"pending", "running", "completed", "failed"} for step in record["steps"])
    ):
        raise BACKUP.SafetyError("A transaction record does not match the supported schema.")
    return record


def show_status() -> int:
    home = BACKUP.home_dir()
    directory_fd = open_transaction_directory(home, create=False)
    if directory_fd is None:
        print("No project-update transaction records.")
        return 0
    try:
        filenames = sorted(
            name for name in os.listdir(directory_fd)
            if name.startswith("project-") and name.endswith(".json")
        )
        records = [read_record(directory_fd, name) for name in filenames]
    finally:
        os.close(directory_fd)

    incomplete = [record for record in records if record["status"] != "completed"]
    if not incomplete:
        if records:
            latest = records[-1]
            print(f"No incomplete project-update transactions. Latest completed: {latest['transaction_id']}.")
        else:
            print("No project-update transaction records.")
        return 0

    for record in incomplete:
        print(f"Project transaction {record['transaction_id']}: {record['status']} (application set: complete workstation)")
        for step in record["steps"]:
            if step["status"] != "pending":
                print(f"  {step['name']}: {step['status']}")
        print("  This may be an interrupted run or a recorded failure.")
        print("  Status inspection is read-only; no package, service, mount or config recovery is attempted.")
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="execute and journal the project installation/update")
    mode.add_argument("--status", action="store_true", help="inspect private project-update journals without changing files")
    args = parser.parse_args()

    if os.geteuid() == 0:
        print("Refusing: run as the normal desktop user, never with sudo.", file=sys.stderr)
        return 3
    try:
        if args.status:
            return show_status()
        project_root = Path(__file__).resolve().parents[2]
        return execute_transaction(project_root, apply=args.apply)
    except (OSError, ValueError, BACKUP.SafetyError) as exc:
        print(f"Refusing: {type(exc).__name__}; inspect the local project state before retrying.", file=sys.stderr)
        return 4


if __name__ == "__main__":
    raise SystemExit(main())
