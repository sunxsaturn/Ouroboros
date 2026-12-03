#!/usr/bin/env python3
"""Safe, allowlisted configuration snapshots for Ouroboros.

Only the project-managed Hyprland Lua config is included in this first M3
increment. Restore is plan-only unless --apply is supplied. No sudo, package
changes, service changes, mount traversal, or access to /mnt/storage occurs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import stat
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

FORMAT_VERSION = 1
# Capture the platform capability before tests or callers wrap os.open for fault injection.
_OPEN_SUPPORTS_DIR_FD = os.open in os.supports_dir_fd
MAX_MANIFEST_BYTES = 1024 * 1024
ALLOWED_RELATIVE_PATHS = (".config/hypr/hyprland.lua",)
BACKUP_RELATIVE = Path(".local/share/arch-hyprland-desktop/backups")
PROTECTED = Path("/mnt/storage")


class SafetyError(Exception):
    pass


class JournalPublicationUncertain(SafetyError):
    """The pending journal was renamed into place but its directory sync failed."""


class JournalCleanupUncertain(SafetyError):
    """The journal was unlinked, but persistence of that removal is unconfirmed."""



def home_dir() -> Path:
    home = Path(os.environ.get("HOME", str(Path.home()))).expanduser().absolute()
    if home == PROTECTED or PROTECTED in home.parents:
        raise SafetyError("Refusing to use /mnt/storage as the home or backup location.")
    current = Path(home.anchor)
    for part in home.parts[1:]:
        current = current / part
        if current.is_symlink():
            raise SafetyError(f"Refusing symlink in home path: {current}")
    return home


def ensure_inside_home(path: Path, home: Path) -> Path:
    absolute = Path(os.path.abspath(path))
    try:
        absolute.relative_to(home)
    except ValueError as exc:
        raise SafetyError("Refusing a path outside the current user's home directory.") from exc
    if absolute == PROTECTED or PROTECTED in absolute.parents:
        raise SafetyError("Refusing any path under the protected /mnt/storage location.")
    return absolute


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def copy_verified_payload(path: Path, output, expected_digest: str, expected_size: int) -> None:
    """Copy a pinned, no-follow regular payload and recheck it while reading."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        raise SafetyError("Snapshot payload changed or became unsafe before restore.") from exc
    digest = hashlib.sha256()
    size = 0
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise SafetyError("Snapshot payload is no longer a regular file.")
        with os.fdopen(fd, "rb") as source:
            fd = -1
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                output.write(chunk)
                digest.update(chunk)
                size += len(chunk)
    finally:
        if fd >= 0:
            os.close(fd)
    if size != expected_size or digest.hexdigest() != expected_digest:
        raise SafetyError("Snapshot payload changed after verification; refusing restore.")


def backup_root(home: Path) -> Path:
    return ensure_inside_home(home / BACKUP_RELATIVE, home)


def fsync_directory(path: Path) -> None:
    """Persist directory-entry changes where the platform supports it."""
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    fd = os.open(path, flags)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def fsync_file(path: Path) -> None:
    """Flush a completed file's data and metadata to the filesystem."""
    with path.open("rb+") as stream:
        os.fsync(stream.fileno())


def reject_symlink_components(path: Path, stop: Path) -> None:
    try:
        relative = path.relative_to(stop)
    except ValueError as exc:
        raise SafetyError("Path is not contained by the expected directory.") from exc
    current = stop
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise SafetyError(f"Refusing symlink path component: {current}")


def open_source_beneath_home(source: Path, home: Path) -> int:
    """Open an allowlisted source by walking pinned, no-follow directory descriptors."""
    nofollow = getattr(os, "O_NOFOLLOW", None)
    directory = getattr(os, "O_DIRECTORY", None)
    if nofollow is None or directory is None or not _OPEN_SUPPORTS_DIR_FD:
        raise SafetyError("Safe descriptor-relative source opening is unavailable on this platform.")
    try:
        relative = source.relative_to(home)
    except ValueError as exc:
        raise SafetyError("Snapshot source is outside the current home directory.") from exc
    if not relative.parts:
        raise SafetyError("Snapshot source path is empty.")

    directory_flags = os.O_RDONLY | directory | nofollow | getattr(os, "O_CLOEXEC", 0)
    file_flags = os.O_RDONLY | nofollow | getattr(os, "O_CLOEXEC", 0)
    parent_fd = -1
    try:
        parent_fd = os.open(home, directory_flags)
        for component in relative.parts[:-1]:
            next_fd = os.open(component, directory_flags, dir_fd=parent_fd)
            os.close(parent_fd)
            parent_fd = next_fd
        return os.open(relative.parts[-1], file_flags, dir_fd=parent_fd)
    except OSError as exc:
        raise SafetyError("Snapshot source path changed or became unsafe before it could be opened.") from exc
    finally:
        if parent_fd >= 0:
            os.close(parent_fd)


def copy_source_snapshot(source: Path, target: Path, home: Path) -> int:
    """Copy a pinned regular source without following a final-component symlink."""
    source_fd = open_source_beneath_home(source, home)

    try:
        before = os.fstat(source_fd)
        if not stat.S_ISREG(before.st_mode):
            raise SafetyError("Snapshot source is no longer a regular file.")
        mode = stat.S_IMODE(before.st_mode)
        if mode not in (0o600, 0o640, 0o644):
            raise SafetyError("Snapshot source permissions changed to an unsafe mode.")
        copied = 0
        with os.fdopen(source_fd, "rb") as input_stream:
            source_fd = -1
            with target.open("xb") as output_stream:
                for chunk in iter(lambda: input_stream.read(1024 * 1024), b""):
                    output_stream.write(chunk)
                    copied += len(chunk)
                output_stream.flush()
                os.fsync(output_stream.fileno())
            after = os.fstat(input_stream.fileno())
        stable_fields = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns")
        if any(getattr(before, field) != getattr(after, field) for field in stable_fields):
            raise SafetyError("Snapshot source changed while it was being copied.")
        if copied != before.st_size:
            raise SafetyError("Snapshot source size changed while it was being copied.")
        return mode
    finally:
        if source_fd >= 0:
            os.close(source_fd)


def create_snapshot() -> Path:
    home = home_dir()
    root = backup_root(home)
    reject_symlink_components(root, home)

    entries = []
    for relative in ALLOWED_RELATIVE_PATHS:
        source = ensure_inside_home(home / relative, home)
        reject_symlink_components(source, home)
        if source.is_symlink():
            raise SafetyError(f"Refusing symlink source: {relative}")
        if not source.exists():
            continue
        if not source.is_file():
            raise SafetyError(f"Refusing non-regular source: {relative}")
        source_mode = stat.S_IMODE(source.stat().st_mode)
        if source_mode not in (0o600, 0o640, 0o644):
            raise SafetyError(f"Refusing unsafe source permissions: {relative}")
        entries.append((relative, source))

    if not entries:
        raise SafetyError("No allowlisted project-managed files exist; nothing was backed up.")

    # Validate every source before creating backup directories or files.
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if root.is_symlink() or not root.is_dir():
        raise SafetyError("Backup directory must be a real directory, not a symlink.")
    # Backups can contain private desktop configuration even when the source
    # file was intentionally readable by other local users.
    os.chmod(root, 0o700)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    temp_dir = Path(tempfile.mkdtemp(prefix=".snapshot-", dir=root))
    try:
        records = []
        for relative, source in entries:
            relative_path = Path(relative)
            target_directory = temp_dir / "files"
            directories = [target_directory]
            for component in relative_path.parent.parts:
                target_directory = target_directory / component
                directories.append(target_directory)
            for directory in directories:
                directory.mkdir(mode=0o700, exist_ok=True)
                if directory.is_symlink() or not directory.is_dir():
                    raise SafetyError("Snapshot payload directories must be real directories.")
                os.chmod(directory, 0o700)
            target = target_directory / relative_path.name
            source_mode = copy_source_snapshot(source, target, home)
            os.chmod(target, 0o600)
            fsync_file(target)
            records.append({
                "path": relative,
                "sha256": sha256_file(target),
                "size": target.stat().st_size,
                "mode": source_mode,
            })
        manifest = {
            "format_version": FORMAT_VERSION,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "scope": "allowlisted-user-configuration",
            "files": records,
        }
        manifest_path = temp_dir / "manifest.json"
        manifest_path.write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        os.chmod(manifest_path, 0o600)
        fsync_file(manifest_path)
        # Persist nested payload directory entries before publishing the snapshot.
        for directory in sorted(
            (path for path in temp_dir.rglob("*") if path.is_dir()),
            key=lambda path: len(path.parts),
            reverse=True,
        ):
            fsync_directory(directory)
        fsync_directory(temp_dir)
        final = root / f"snapshot-{stamp}"
        suffix = 1
        while final.exists():
            final = root / f"snapshot-{stamp}-{suffix}"
            suffix += 1
        os.replace(temp_dir, final)
        # Persist the published snapshot name in the backup-root directory.
        try:
            fsync_directory(root)
        except OSError as exc:
            raise SafetyError(
                f"Snapshot was published at {final}, but backup-directory fsync "
                "failed; its crash durability is unconfirmed. Verify it before relying on it."
            ) from exc
        return final
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise SafetyError("Snapshot manifest contains duplicate JSON keys.")
        result[key] = value
    return result


def verify_snapshot_payload(path: Path, expected_digest: str, expected_size: int) -> None:
    """Hash a pinned, no-follow regular payload descriptor during verification."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        raise SafetyError("Snapshot file is missing or unsafe.") from exc
    digest = hashlib.sha256()
    size = 0
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise SafetyError("Snapshot payload must be a regular file.")
        with os.fdopen(fd, "rb") as stream:
            fd = -1
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
                size += len(chunk)
    finally:
        if fd >= 0:
            os.close(fd)
    if size != expected_size or digest.hexdigest() != expected_digest:
        raise SafetyError("Snapshot payload Checksum mismatch.")


def load_and_verify(snapshot: Path, home: Path) -> tuple[dict, list[tuple[str, Path]]]:
    snapshot = ensure_inside_home(snapshot, home)
    reject_symlink_components(snapshot, home)
    if snapshot.is_symlink() or not snapshot.is_dir():
        raise SafetyError("Snapshot must be an existing, non-symlink directory.")
    manifest_path = snapshot / "manifest.json"
    try:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        manifest_fd = os.open(manifest_path, flags)
        try:
            manifest_stat = os.fstat(manifest_fd)
            if not stat.S_ISREG(manifest_stat.st_mode):
                raise SafetyError("Snapshot manifest must be a regular file.")
            with os.fdopen(manifest_fd, "rb") as stream:
                manifest_fd = -1
                manifest_bytes = stream.read(MAX_MANIFEST_BYTES + 1)
                if len(manifest_bytes) > MAX_MANIFEST_BYTES:
                    raise SafetyError("Snapshot manifest exceeds the 1 MiB safety limit.")
        finally:
            if manifest_fd >= 0:
                os.close(manifest_fd)
        manifest = json.loads(
            manifest_bytes.decode("utf-8"),
            object_pairs_hook=_unique_json_object,
        )
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError, SafetyError) as exc:
        raise SafetyError(f"Cannot read snapshot manifest: {exc}") from exc
    if not isinstance(manifest, dict) or set(manifest) != {
        "format_version", "created_at", "scope", "files"
    }:
        raise SafetyError("Snapshot manifest has an invalid schema.")
    if type(manifest.get("format_version")) is not int or manifest["format_version"] != FORMAT_VERSION:
        raise SafetyError("Unsupported snapshot format version.")
    if not isinstance(manifest.get("created_at"), str) or not manifest["created_at"]:
        raise SafetyError("Snapshot manifest has an invalid creation timestamp.")
    if manifest.get("scope") != "allowlisted-user-configuration":
        raise SafetyError("Snapshot manifest has an invalid scope.")
    records = manifest.get("files")
    if not isinstance(records, list) or not records:
        raise SafetyError("Snapshot contains no file records.")

    verified = []
    seen = set()
    for record in records:
        if not isinstance(record, dict) or set(record) != {"path", "sha256", "size", "mode"}:
            raise SafetyError("Snapshot contains an invalid file record.")
        relative = record.get("path")
        if not isinstance(relative, str) or relative not in ALLOWED_RELATIVE_PATHS or relative in seen:
            raise SafetyError("Snapshot contains an unknown or duplicate path.")
        seen.add(relative)
        digest = record.get("sha256")
        size = record.get("size")
        if not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
            raise SafetyError(f"Invalid checksum metadata: {relative}")
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            raise SafetyError(f"Invalid payload size metadata: {relative}")
        stored = snapshot / "files" / relative
        reject_symlink_components(stored, snapshot)
        verify_snapshot_payload(stored, digest, size)
        mode = record.get("mode")
        if type(mode) is not int or mode not in (0o600, 0o640, 0o644):
            raise SafetyError(f"Unsafe or invalid file mode: {relative}")
        destination = ensure_inside_home(home / relative, home)
        reject_symlink_components(destination, home)
        verified.append((relative, stored))
    return manifest, verified



def restore_journal_path(home: Path) -> Path:
    return backup_root(home) / "restore-pending.json"


def write_restore_journal(home: Path, record: dict) -> Path:
    """Durably publish a private intent record before replacing live config."""
    root = backup_root(home)
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if root.is_symlink() or not root.is_dir():
        raise SafetyError("Restore journal directory must be a real directory.")
    os.chmod(root, 0o700)
    journal = restore_journal_path(home)
    if journal.exists() or journal.is_symlink():
        raise SafetyError("An unfinished restore transaction exists; inspect restore-pending.json before retrying.")
    fd, temp_name = tempfile.mkstemp(prefix=".restore-journal-", dir=root)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(record, stream, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temp_name, 0o600)
        fsync_file(Path(temp_name))
        os.replace(temp_name, journal)
        try:
            fsync_directory(root)
        except OSError as exc:
            raise JournalPublicationUncertain(
                "Pending restore journal was published, but backup-directory fsync failed; "
                "its crash durability is unconfirmed. The original configuration was not replaced; "
                "inspect restore status before retrying."
            ) from exc
        return journal
    except Exception:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise


def clear_restore_journal(home: Path) -> None:
    """Remove the intent record only after the destination directory is synced."""
    journal = restore_journal_path(home)
    try:
        journal.unlink()
    except FileNotFoundError:
        return
    try:
        fsync_directory(journal.parent)
    except OSError as exc:
        raise JournalCleanupUncertain(
            "Pending restore journal was removed from the current filesystem namespace, "
            "but backup-directory fsync failed; crash durability of the removal is unconfirmed "
            "and the journal may reappear after a crash. Inspect restore status and the "
            "allowlisted configuration before relying on this cleanup."
        ) from exc



def open_restore_journal_beneath_home(home: Path) -> int | None:
    """Open the pending journal safely, or return None when it is absent."""
    nofollow = getattr(os, "O_NOFOLLOW", None)
    directory = getattr(os, "O_DIRECTORY", None)
    if nofollow is None or directory is None or not _OPEN_SUPPORTS_DIR_FD:
        raise SafetyError("Safe descriptor-relative journal opening is unavailable on this platform.")
    journal = restore_journal_path(home)
    try:
        relative = journal.relative_to(home)
    except ValueError as exc:
        raise SafetyError("Pending restore journal is outside the current home directory.") from exc
    if not relative.parts:
        raise SafetyError("Pending restore journal path is empty.")
    directory_flags = os.O_RDONLY | directory | nofollow | getattr(os, "O_CLOEXEC", 0)
    file_flags = os.O_RDONLY | nofollow | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0)
    parent_fd = -1
    try:
        parent_fd = os.open(home, directory_flags)
        for component in relative.parts[:-1]:
            next_fd = os.open(component, directory_flags, dir_fd=parent_fd)
            os.close(parent_fd)
            parent_fd = next_fd
        return os.open(relative.parts[-1], file_flags, dir_fd=parent_fd)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise SafetyError("Pending restore journal path changed or became unsafe before it could be opened.") from exc
    finally:
        if parent_fd >= 0:
            os.close(parent_fd)


def sha256_allowlisted_destination(home: Path, relative: str) -> str | None:
    """Hash the current allowlisted config through pinned no-follow descriptors."""
    if relative not in ALLOWED_RELATIVE_PATHS:
        raise SafetyError("Refusing to inspect a destination outside the allowlist.")
    nofollow = getattr(os, "O_NOFOLLOW", None)
    directory = getattr(os, "O_DIRECTORY", None)
    if nofollow is None or directory is None or not _OPEN_SUPPORTS_DIR_FD:
        raise SafetyError("Safe descriptor-relative destination inspection is unavailable on this platform.")
    relative_path = Path(relative)
    directory_flags = os.O_RDONLY | directory | nofollow | getattr(os, "O_CLOEXEC", 0)
    file_flags = os.O_RDONLY | nofollow | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0)
    parent_fd = -1
    file_fd = -1
    try:
        parent_fd = os.open(home, directory_flags)
        for component in relative_path.parts[:-1]:
            try:
                next_fd = os.open(component, directory_flags, dir_fd=parent_fd)
            except FileNotFoundError:
                return None
            os.close(parent_fd)
            parent_fd = next_fd
        try:
            file_fd = os.open(relative_path.parts[-1], file_flags, dir_fd=parent_fd)
        except FileNotFoundError:
            return None
        info = os.fstat(file_fd)
        if not stat.S_ISREG(info.st_mode):
            raise SafetyError("Current allowlisted configuration is not a regular file.")
        digest = hashlib.sha256()
        with os.fdopen(file_fd, "rb") as stream:
            file_fd = -1
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
            after = os.fstat(stream.fileno())
        stable_fields = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns")
        if any(getattr(info, field) != getattr(after, field) for field in stable_fields):
            raise SafetyError("Current allowlisted configuration changed during status inspection.")
        return digest.hexdigest()
    except OSError as exc:
        raise SafetyError("Current allowlisted configuration path changed or became unsafe during status inspection.") from exc
    finally:
        if file_fd >= 0:
            os.close(file_fd)
        if parent_fd >= 0:
            os.close(parent_fd)


def inspect_restore_journal(home: Path) -> int:
    """Validate and classify a pending restore journal without changing files."""
    fd = open_restore_journal_beneath_home(home)
    if fd is None:
        print("No pending restore transaction.")
        return 0
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600:
            raise SafetyError("Pending restore journal must be a regular file with mode 0600.")
        if info.st_size > MAX_MANIFEST_BYTES:
            raise SafetyError("Pending restore journal exceeds the 1 MiB safety limit.")
        with os.fdopen(fd, "rb") as stream:
            fd = -1
            raw = stream.read(MAX_MANIFEST_BYTES + 1)
    finally:
        if fd >= 0:
            os.close(fd)
    if len(raw) > MAX_MANIFEST_BYTES:
        raise SafetyError("Pending restore journal exceeds the 1 MiB safety limit.")
    try:
        record = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_json_object)
    except (UnicodeError, json.JSONDecodeError, RecursionError, SafetyError) as exc:
        raise SafetyError("Pending restore journal is invalid.") from exc
    required = {"format_version", "state", "path", "snapshot", "intended_sha256",
                "original_exists", "original_sha256", "original_mode"}
    if not isinstance(record, dict) or set(record) != required:
        raise SafetyError("Pending restore journal has an invalid schema.")
    if type(record["format_version"]) is not int or record["format_version"] != 1:
        raise SafetyError("Pending restore journal has an unsupported format version.")
    relative = record["path"]
    if record["state"] != "prepared" or relative not in ALLOWED_RELATIVE_PATHS:
        raise SafetyError("Pending restore journal has an invalid state or allowlisted path.")
    snapshot_value = record["snapshot"]
    if not isinstance(snapshot_value, str):
        raise SafetyError("Pending restore journal snapshot path is invalid.")
    snapshot_relative = Path(snapshot_value)
    if snapshot_relative.is_absolute() or not snapshot_relative.parts or ".." in snapshot_relative.parts:
        raise SafetyError("Pending restore journal snapshot path is unsafe.")
    snapshot = ensure_inside_home(home / snapshot_relative, home)
    manifest, verified = load_and_verify(snapshot, home)
    saved = next((item for item in manifest["files"] if item["path"] == relative), None)
    if saved is None or not any(path == relative for path, _ in verified):
        raise SafetyError("Pending restore journal snapshot does not contain its allowlisted file.")
    intended = record["intended_sha256"]
    if not isinstance(intended, str) or re.fullmatch(r"[0-9a-f]{64}", intended) is None or intended != saved["sha256"]:
        raise SafetyError("Pending restore journal intended checksum does not match its snapshot.")
    exists = record["original_exists"]
    original_digest, original_mode = record["original_sha256"], record["original_mode"]
    if type(exists) is not bool:
        raise SafetyError("Pending restore journal original-existence field is invalid.")
    if exists:
        if not isinstance(original_digest, str) or re.fullmatch(r"[0-9a-f]{64}", original_digest) is None:
            raise SafetyError("Pending restore journal original checksum is invalid.")
        if type(original_mode) is not int or original_mode not in (0o600, 0o640, 0o644):
            raise SafetyError("Pending restore journal original mode is invalid.")
    elif original_digest is not None or original_mode is not None:
        raise SafetyError("Pending restore journal has inconsistent original metadata.")
    destination = ensure_inside_home(home / relative, home)
    reject_symlink_components(destination, home)
    current_digest = sha256_allowlisted_destination(home, relative)
    if current_digest == intended:
        assessment = "matches the intended restored snapshot"
    elif exists and current_digest == original_digest:
        assessment = "matches the recorded pre-restore configuration"
    elif not exists and current_digest is None:
        assessment = "matches the recorded pre-restore absence"
    else:
        assessment = "matches neither recorded state"
    print("Pending restore journal: valid")
    print(f"Allowlisted path: {relative}")
    print(f"Verified snapshot: {snapshot}")
    print(f"Current configuration: {assessment}")
    print("Read-only inspection only; no files were changed and no recovery was attempted.")
    return 0

def restore_snapshot(snapshot: Path, apply: bool) -> int:
    home = home_dir()
    journal = restore_journal_path(home)
    if journal.exists() or journal.is_symlink():
        raise SafetyError(
            "An unfinished restore transaction is recorded in "
            f"{journal}. Inspect the current allowlisted configuration and the "
            "journal before retrying; automatic recovery is intentionally not guessed."
        )
    manifest, files = load_and_verify(snapshot, home)
    print(f"Snapshot verified: {snapshot}")
    print(f"Created: {manifest.get('created_at', 'unknown')}")
    for relative, _ in files:
        print(f"{'RESTORE' if apply else 'PLAN ONLY'}: {relative}")
    if not apply:
        print("No files changed. Re-run with --apply to restore the allowlisted files.")
        return 0
    safety_snapshot = None
    if any((home / relative).exists() for relative, _ in files):
        safety_snapshot = create_snapshot()
        print(f"Pre-restore safety snapshot: {safety_snapshot}")
    for relative, stored in files:
        destination = ensure_inside_home(home / relative, home)
        reject_symlink_components(destination, home)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.is_symlink():
            raise SafetyError(f"Refusing symlink destination: {relative}")
        record = next(r for r in manifest["files"] if r["path"] == relative)
        original_exists = destination.exists()
        original_digest = sha256_file(destination) if original_exists else None
        original_mode = stat.S_IMODE(destination.stat().st_mode) if original_exists else None
        fd, temp_name = tempfile.mkstemp(prefix=".restore-", dir=destination.parent)
        replaced = False
        journal_published = False
        try:
            with os.fdopen(fd, "wb") as output:
                fd = -1
                copy_verified_payload(stored, output, record["sha256"], record["size"])
                output.flush()
                os.fsync(output.fileno())
            os.chmod(temp_name, record["mode"])
            fsync_file(Path(temp_name))
            write_restore_journal(home, {
                "format_version": 1, "state": "prepared", "path": relative,
                "snapshot": str(snapshot.relative_to(home)),
                "intended_sha256": record["sha256"],
                "original_exists": original_exists, "original_sha256": original_digest,
                "original_mode": original_mode,
            })
            journal_published = True
            os.replace(temp_name, destination)
            replaced = True
            fsync_directory(destination.parent)
        except Exception as exc:
            try:
                os.unlink(temp_name)
            except FileNotFoundError:
                pass
            if isinstance(exc, JournalPublicationUncertain):
                raise SafetyError(str(exc)) from exc
            if replaced:
                try:
                    if safety_snapshot is not None:
                        safety_payload = safety_snapshot / "files" / relative
                        safety_manifest = json.loads((safety_snapshot / "manifest.json").read_text(encoding="utf-8"))
                        saved = next(item for item in safety_manifest["files"] if item["path"] == relative)
                        rollback_fd, rollback_name = tempfile.mkstemp(prefix=".rollback-", dir=destination.parent)
                        try:
                            with os.fdopen(rollback_fd, "wb") as output:
                                rollback_fd = -1
                                copy_verified_payload(safety_payload, output, saved["sha256"], saved["size"])
                                output.flush()
                                os.fsync(output.fileno())
                            os.chmod(rollback_name, saved["mode"])
                            fsync_file(Path(rollback_name))
                            os.replace(rollback_name, destination)
                        finally:
                            try:
                                os.unlink(rollback_name)
                            except FileNotFoundError:
                                pass
                    else:
                        destination.unlink(missing_ok=True)
                    fsync_directory(destination.parent)
                    clear_restore_journal(home)
                    journal_published = False
                except Exception as rollback_error:
                    if isinstance(rollback_error, JournalCleanupUncertain):
                        raise SafetyError(
                            f"Rollback for {relative} and its destination-directory sync completed, "
                            "but pending-journal cleanup durability is unconfirmed; the journal "
                            "may reappear after a crash. Inspect restore status and the current "
                            "configuration before retrying."
                        ) from rollback_error
                    raise SafetyError(
                        f"Restore failed and rollback could not be confirmed for {relative}; "
                        "the pending journal was retained when possible."
                    ) from rollback_error
            elif journal_published:
                try:
                    clear_restore_journal(home)
                    journal_published = False
                except Exception as journal_error:
                    if isinstance(journal_error, JournalCleanupUncertain):
                        raise SafetyError(str(journal_error)) from journal_error
                    raise SafetyError(
                        "Restore did not publish the replacement, but pending-journal cleanup "
                        "could not be confirmed; inspect restore-pending.json before retrying."
                    ) from journal_error
            raise SafetyError(f"Restore failed; original configuration preserved for {relative}.") from exc
        try:
            clear_restore_journal(home)
        except Exception as exc:
            if isinstance(exc, JournalCleanupUncertain):
                raise SafetyError(
                    "Restore replacement and destination-directory sync completed, but " + str(exc)
                ) from exc
            raise SafetyError(
                "Restore replacement and destination-directory sync completed, but pending "
                "journal cleanup is unconfirmed; inspect restore-pending.json before retrying."
            ) from exc
        print(f"Restored: {destination}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("create", help="create a verified snapshot of allowlisted config")
    sub.add_parser("status", help="inspect a pending restore journal without changing files")
    verify = sub.add_parser("verify", help="verify a snapshot without changing files")
    verify.add_argument("snapshot", type=Path)
    restore = sub.add_parser("restore", help="plan a restore; --apply is required to write")
    restore.add_argument("snapshot", type=Path)
    restore.add_argument("--apply", action="store_true", help="perform the restore")
    args = parser.parse_args()

    if os.geteuid() == 0:
        print("Refusing: run this user-configuration tool as the normal desktop user, never with sudo.", file=sys.stderr)
        return 3
    try:
        if args.command == "create":
            snapshot = create_snapshot()
            manifest, files = load_and_verify(snapshot, home_dir())
            print(f"Snapshot created and verified: {snapshot}")
            for record in manifest["files"]:
                print(f"Saved: {record['path']} ({record['size']} bytes, SHA-256 {record['sha256']})")
            return 0
        if args.command == "verify":
            manifest, files = load_and_verify(args.snapshot, home_dir())
            print(f"PASS: {len(files)} allowlisted file(s) verified.")
            return 0
        if args.command == "status":
            return inspect_restore_journal(home_dir())
        if args.command == "restore":
            return restore_snapshot(args.snapshot, args.apply)
    except (OSError, SafetyError, ValueError, KeyError, TypeError) as exc:
        print(f"Refusing: {exc}", file=sys.stderr)
        return 4
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
