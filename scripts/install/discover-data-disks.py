#!/usr/bin/env python3
"""Discover and persistently mount every eligible local data filesystem.

This helper never partitions, formats, repairs, or changes filesystem contents.
It skips system/boot mounts, swap, unsupported filesystems, and devices without
a filesystem UUID. Eligible volumes are mounted below /mnt and added to fstab
with nofail so a missing secondary disk cannot prevent boot.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

FILESYSTEMS = {
    "ext2": "ext2",
    "ext3": "ext3",
    "ext4": "ext4",
    "btrfs": "btrfs",
    "xfs": "xfs",
    "vfat": "vfat",
    "fat": "vfat",
    "fat32": "vfat",
    "exfat": "exfat",
    "ntfs": "ntfs3",
    "ntfs3": "ntfs3",
    "f2fs": "f2fs",
    "jfs": "jfs",
}
UUID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{1,63}$")
DEVICE_TYPES = {"part", "disk", "crypt", "lvm", "raid0", "raid1", "raid5", "raid6", "raid10"}
SYSTEM_MOUNTS = {"/", "/boot", "/efi", "/boot/efi", "/usr", "/var", "/home", "/swap"}
# These user-owned volumes are never enrolled in automatic mount changes.
# The Kingston SA400 is also excluded by its hardware model, even if its
# mountpoint or filesystem label changes.
PROTECTED_PATHS = ("/mnt/storage", "/mnt/SSD SATA")
PROTECTED_DEVICE_MODEL = re.compile(r"(?:KINGSTON.*SA400|SA400S37)", re.IGNORECASE)


class MountPlanError(RuntimeError):
    pass


@dataclass(frozen=True)
class Volume:
    uuid: str
    fstype: str
    label: str
    mounted_at: tuple[str, ...]
    readonly: bool
    model: str = ""


@dataclass(frozen=True)
class MountPlan:
    volume: Volume
    target: str
    options: str
    fsck_pass: int
    already_in_fstab: bool


def _as_mountpoints(value: object) -> tuple[str, ...]:
    if isinstance(value, str):
        return (value,) if value else ()
    if isinstance(value, list):
        return tuple(item for item in value if isinstance(item, str) and item)
    return ()


def _walk(nodes: list[dict]):
    for node in nodes:
        yield node
        children = node.get("children")
        if isinstance(children, list):
            yield from _walk(children)


def _walk_with_model(nodes: list[dict], parent_model: str = ""):
    """Yield each block node with its nearest inherited physical-disk model."""
    for node in nodes:
        raw_model = node.get("model")
        model = raw_model.strip() if isinstance(raw_model, str) and raw_model.strip() else parent_model
        yield node, model
        children = node.get("children")
        if isinstance(children, list):
            yield from _walk_with_model(children, model)


def _effective_protected_paths(
    mount_root: Path, protected_paths: tuple[str, ...] | None,
) -> tuple[Path, ...]:
    configured = PROTECTED_PATHS if protected_paths is None else protected_paths
    result: list[Path] = []
    for raw in configured:
        path = Path(raw)
        if not path.is_absolute() or ".." in path.parts:
            raise MountPlanError("Protected storage paths must be absolute, normalized paths.")
        result.append(path)
        if mount_root != Path("/mnt") and path.is_relative_to(Path("/mnt")):
            result.append(mount_root / path.relative_to(Path("/mnt")))
    return tuple(result)


def _is_protected_path(target: str | Path, protected_paths: tuple[Path, ...]) -> bool:
    path = Path(target)
    return any(path == protected or protected in path.parents for protected in protected_paths)


def _is_protected_volume(volume: Volume) -> bool:
    return bool(PROTECTED_DEVICE_MODEL.search(volume.model))


def discover_volumes(document: dict) -> list[Volume]:
    blockdevices = document.get("blockdevices")
    if not isinstance(blockdevices, list):
        raise MountPlanError("lsblk returned no block-device inventory.")
    volumes: list[Volume] = []
    seen: set[str] = set()
    for node, inherited_model in _walk_with_model(blockdevices):
        if not isinstance(node, dict) or node.get("type") not in DEVICE_TYPES:
            continue
        raw_fs = node.get("fstype")
        raw_uuid = node.get("uuid")
        if not isinstance(raw_fs, str) or not isinstance(raw_uuid, str):
            continue
        fstype = FILESYSTEMS.get(raw_fs.casefold())
        uuid = raw_uuid.strip()
        if fstype is None or not UUID_PATTERN.fullmatch(uuid):
            continue
        key = uuid.casefold()
        if key in seen:
            continue
        seen.add(key)
        label = node.get("label") if isinstance(node.get("label"), str) else ""
        readonly = str(node.get("ro", "0")).casefold() in {"1", "true", "yes"}
        raw_model = node.get("model")
        model = raw_model.strip() if isinstance(raw_model, str) and raw_model.strip() else inherited_model
        volumes.append(
            Volume(
                uuid=uuid,
                fstype=fstype,
                label=label,
                mounted_at=_as_mountpoints(node.get("mountpoints")),
                readonly=readonly,
                model=model,
            )
        )
    return volumes


def _slug(label: str) -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "-", label.strip()).strip(".-_")
    value = re.sub(r"-{2,}", "-", value)
    return value[:48].strip(".-_") or ""


def _under_mnt(target: str, mount_root: Path = Path("/mnt")) -> bool:
    path = Path(target)
    return path.is_absolute() and path.parent == mount_root and path.name not in {"", ".", ".."}


def _is_system_mount(target: str) -> bool:
    return target in SYSTEM_MOUNTS or target.startswith(("/boot/", "/efi/", "/usr/", "/var/", "/home/"))


def _is_removable_session_mount(target: str) -> bool:
    return target.startswith(("/run/media/", "/media/"))


def _fstab_unescape(value: str) -> str:
    return value.replace(r"\040", " ").replace(r"\011", "\t").replace(r"\134", "\\")


def _fstab_escape(value: str) -> str:
    return value.replace("\\", r"\134").replace(" ", r"\040").replace("\t", r"\011")


def _parse_fstab(contents: str) -> tuple[dict[str, tuple[str, str]], dict[str, str]]:
    by_uuid: dict[str, tuple[str, str]] = {}
    by_target: dict[str, str] = {}
    for raw in contents.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        fields = line.split()
        if len(fields) < 4:
            continue
        source, target, fstype = fields[:3]
        target = _fstab_unescape(target)
        by_target[target] = source
        if source.startswith("UUID="):
            uuid = source[5:].casefold()
            previous = by_uuid.get(uuid)
            entry = (target, fstype)
            if previous and previous != entry:
                raise MountPlanError("The existing fstab contains conflicting entries for one filesystem UUID.")
            by_uuid[uuid] = entry
    return by_uuid, by_target


def _options(volume: Volume, uid: int, gid: int) -> tuple[str, int]:
    common = ["defaults", "nofail", "x-systemd.device-timeout=10s"]
    if volume.readonly:
        common.append("ro")
    if volume.fstype in {"vfat", "exfat", "ntfs3"}:
        common.extend((f"uid={uid}", f"gid={gid}", "umask=0022"))
        if volume.fstype == "ntfs3":
            common.append("windows_names")
        elif volume.fstype == "vfat":
            common.extend(("shortname=winnt", "utf8"))
        return ",".join(common), 0
    common.append("noatime")
    return ",".join(common), 2 if volume.fstype in {"ext2", "ext3", "ext4"} else 0


def _target_for(volume: Volume, used: set[str], mount_root: Path) -> str:
    stem = _slug(volume.label) or f"volume-{volume.uuid[:8]}"
    candidates = [stem, f"{stem}-{volume.uuid[:8]}"]
    for index in range(2, 100):
        candidates.append(f"{stem}-{volume.uuid[:8]}-{index}")
    for name in candidates:
        target = str(mount_root / name)
        if target in used:
            continue
        path = Path(target)
        if path.is_symlink():
            continue
        if path.exists():
            if not path.is_dir():
                continue
            try:
                if any(path.iterdir()):
                    continue
            except OSError:
                continue
        return target
    raise MountPlanError("Could not allocate a unique empty mountpoint below /mnt.")


def build_plan(
    volumes: list[Volume],
    fstab_contents: str,
    mount_root: Path = Path("/mnt"),
    uid: int = 1000,
    gid: int = 1000,
    protected_paths: tuple[str, ...] | None = None,
) -> list[MountPlan]:
    if mount_root != Path("/mnt"):
        # A private alternate mount root is supported only by the test harness.
        if not os.environ.get("OUROBOROS_TEST_MOUNT_ROOT"):
            raise MountPlanError("The production mount root is fixed at /mnt.")
    by_uuid, by_target = _parse_fstab(fstab_contents)
    protected = _effective_protected_paths(mount_root, protected_paths)
    protected_strings = {str(path) for path in protected}
    used = set(by_target) | protected_strings
    plans: list[MountPlan] = []
    for volume in volumes:
        uuid_key = volume.uuid.casefold()
        mounted = volume.mounted_at
        # Never alter, enroll, or mount a protected path/device, including an
        # already-mounted protected volume or a stale protected fstab target.
        if _is_protected_volume(volume) or any(_is_protected_path(item, protected) for item in mounted):
            continue
        data_mounts = [item for item in mounted if _under_mnt(item, mount_root)]
        if any(_is_system_mount(item) for item in mounted):
            continue
        if mounted and not data_mounts and not any(_is_removable_session_mount(item) for item in mounted):
            # System-owned mounts are left untouched. Desktop auto-mounted removable
            # volumes still receive a stable /mnt fstab entry for the next boot.
            continue

        existing = by_uuid.get(uuid_key)
        if existing:
            target, existing_fs = existing
            if _is_protected_path(target, protected):
                continue
            expected_fstypes = {volume.fstype}
            if volume.fstype == "ntfs3":
                expected_fstypes.add("ntfs")
            if existing_fs not in expected_fstypes:
                raise MountPlanError(f"Existing fstab filesystem type conflicts for UUID {volume.uuid}.")
            if not _under_mnt(target, mount_root):
                continue
            if data_mounts and target not in data_mounts:
                raise MountPlanError(f"Mounted path conflicts with the existing fstab target for UUID {volume.uuid}.")
            options = _options(volume, uid, gid)[0]
            plans.append(MountPlan(volume, target, options, _options(volume, uid, gid)[1], True))
            used.add(target)
            continue

        if data_mounts:
            target = data_mounts[0]
            if not _under_mnt(target, mount_root):
                continue
        else:
            target = _target_for(volume, used, mount_root)
        if target in by_target and by_target[target] != f"UUID={volume.uuid}":
            target = _target_for(
                Volume(volume.uuid, volume.fstype, f"{volume.label}-{volume.uuid[:8]}", (), volume.readonly),
                used,
                mount_root,
            )
        options, fsck_pass = _options(volume, uid, gid)
        plans.append(MountPlan(volume, target, options, fsck_pass, False))
        used.add(target)
    return plans


def _normalize_mountpoint_fields(nodes: list[dict]) -> None:
    """Normalize old and new util-linux mountpoint JSON schemas in place."""
    for node in nodes:
        if not isinstance(node, dict):
            continue
        if "mountpoints" not in node:
            single = node.get("mountpoint")
            node["mountpoints"] = [single] if isinstance(single, str) and single else []
        children = node.get("children")
        if isinstance(children, list):
            _normalize_mountpoint_fields(children)


def _load_lsblk(apply: bool) -> dict:
    if not apply and os.environ.get("OUROBOROS_TEST_LSBLK_JSON"):
        try:
            document = json.loads(os.environ["OUROBOROS_TEST_LSBLK_JSON"])
        except json.JSONDecodeError as exc:
            raise MountPlanError("The supplied block-device inventory is invalid JSON.") from exc
        if not isinstance(document, dict) or not isinstance(document.get("blockdevices"), list):
            raise MountPlanError("The supplied block-device inventory has no blockdevices list.")
        return document

    executable = shutil.which("lsblk")
    if not executable:
        raise MountPlanError(
            "The lsblk utility is unavailable. Install the official Arch package "
            "'util-linux' before running storage preflight; no disk changes were made."
        )

    base = [executable, "--json", "--paths", "--output"]
    attempts = [
        (base + ["NAME,TYPE,FSTYPE,LABEL,UUID,MOUNTPOINTS,RO,MODEL"], "MOUNTPOINTS"),
        (base + ["NAME,TYPE,FSTYPE,LABEL,UUID,MOUNTPOINT,RO,MODEL"], "MOUNTPOINT"),
    ]
    last_error = ""
    for index, (command, mount_column) in enumerate(attempts):
        try:
            result = subprocess.run(
                command, capture_output=True, text=True, timeout=15, check=False,
            )
        except FileNotFoundError as exc:
            raise MountPlanError(
                "The lsblk executable disappeared during storage preflight; no disk changes were made."
            ) from exc
        except PermissionError as exc:
            raise MountPlanError(
                "Permission was denied while reading the block-device inventory; no disk changes were made."
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise MountPlanError(
                "lsblk did not finish its read-only block-device inventory within 15 seconds; "
                "storage setup stopped without changing disks."
            ) from exc

        if result.returncode:
            last_error = (result.stderr or result.stdout or "").strip()
            unknown_mountpoints = (
                index == 0
                and "MOUNTPOINTS" in last_error.upper()
                and any(word in last_error.casefold() for word in ("unknown", "invalid", "unrecognized", "column"))
            )
            if unknown_mountpoints:
                continue
            detail = f" Details from lsblk: {last_error}" if last_error else ""
            raise MountPlanError(
                f"Read-only block-device inventory failed (exit {result.returncode}).{detail} "
                "No disk changes were made."
            )

        try:
            document = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise MountPlanError(
                "lsblk completed but returned invalid JSON; storage setup stopped without changing disks."
            ) from exc
        if not isinstance(document, dict) or not isinstance(document.get("blockdevices"), list):
            raise MountPlanError(
                "lsblk returned JSON without a valid blockdevices list; no disk changes were made."
            )
        _normalize_mountpoint_fields(document["blockdevices"])
        return document

    detail = f" Details from lsblk: {last_error}" if last_error else ""
    raise MountPlanError(
        "This util-linux version does not expose either supported mountpoint column."
        f"{detail} Storage setup stopped without changing disks."
    )


def _read_fstab(apply: bool) -> tuple[Path, str]:
    if not apply and os.environ.get("OUROBOROS_TEST_FSTAB"):
        path = Path(os.environ["OUROBOROS_TEST_FSTAB"])
        return path, path.read_text(encoding="utf-8") if path.exists() else ""
    path = Path("/etc/fstab")
    return path, path.read_text(encoding="utf-8") if path.exists() else ""


def _prepare_target(
    target: str, require_empty: bool = True,
    protected_paths: tuple[str, ...] | None = None,
) -> None:
    path = Path(target)
    protected = _effective_protected_paths(Path("/mnt"), protected_paths)
    if _is_protected_path(path, protected):
        raise MountPlanError(f"Refusing to create or mount a protected user-data path: {target}")
    if not _under_mnt(target):
        raise MountPlanError("Generated mountpoint is not a direct child of /mnt.")
    if path.is_symlink():
        raise MountPlanError(f"Refusing a symlink mountpoint: {target}")
    if path.exists():
        if not path.is_dir():
            raise MountPlanError(f"Refusing a non-directory mountpoint: {target}")
        if require_empty and any(path.iterdir()):
            raise MountPlanError(f"Refusing to mount over a non-empty path: {target}")
    else:
        path.mkdir(mode=0o755)


def _write_fstab(path: Path, original: str, plans: list[MountPlan]) -> None:
    additions = [
        f"UUID={plan.volume.uuid}\t{_fstab_escape(plan.target)}\t{plan.volume.fstype}\t{plan.options}\t0\t{plan.fsck_pass}"
        for plan in plans if not plan.already_in_fstab
    ]
    if not additions:
        return
    stamp = __import__("datetime").datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = path.with_name(f"{path.name}.backup.{stamp}")
    suffix = 0
    while backup.exists():
        suffix += 1
        backup = path.with_name(f"{path.name}.backup.{stamp}.{suffix}")
    temporary = None
    try:
        shutil.copy2(path, backup)
        fd, temporary_name = tempfile.mkstemp(prefix=".fstab.ouroboros.", dir=path.parent)
        temporary = Path(temporary_name)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(original)
            if original and not original.endswith("\n"):
                stream.write("\n")
            stream.write("# Ouroboros: automatically discovered data filesystems\n")
            stream.write("\n".join(additions) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        result = subprocess.run(
            ["findmnt", "--verify", "--verbose", "--tab-file", str(temporary)],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        if result.returncode:
            raise MountPlanError("findmnt rejected the proposed fstab; the original was preserved.")
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def run(apply: bool) -> int:
    if apply:
        if os.geteuid() != 0:
            raise MountPlanError("Apply mode must run through sudo.")
        if not Path("/etc/os-release").is_file() or "ID=arch" not in Path("/etc/os-release").read_text(encoding="utf-8"):
            raise MountPlanError("Apply mode is supported only on Arch Linux.")
    document = _load_lsblk(apply)
    fstab_path, fstab_contents = _read_fstab(apply)
    mount_root = Path("/mnt")
    if not apply and os.environ.get("OUROBOROS_TEST_MOUNT_ROOT"):
        mount_root = Path(os.environ["OUROBOROS_TEST_MOUNT_ROOT"])
    uid = int(os.environ.get("SUDO_UID", os.getuid())) if apply else os.getuid()
    gid = int(os.environ.get("SUDO_GID", os.getgid())) if apply else os.getgid()
    volumes = discover_volumes(document)
    plans = build_plan(volumes, fstab_contents, mount_root, uid, gid)
    if not plans:
        print("No eligible unprotected data filesystems were found. Protected user data, system, boot and swap volumes were left untouched.")
        return 0
    print(f"Eligible unprotected data filesystems: {len(plans)}")
    print("Protected and excluded: /mnt/storage, /mnt/SSD SATA, and Kingston SA400 devices.")
    for plan in plans:
        state = "already persistent" if plan.already_in_fstab else "will be added to /etc/fstab"
        print(f"  {plan.volume.fstype}: {plan.target} ({state})")
    if not apply:
        print("PLAN ONLY — no directories, filesystems, mounts or fstab entries were changed.")
        return 0

    if Path("/mnt").is_symlink() or not Path("/mnt").is_dir():
        raise MountPlanError("/mnt must be an existing, non-symlink directory.")
    for plan in plans:
        if plan.target not in plan.volume.mounted_at:
            _prepare_target(plan.target, require_empty=not plan.already_in_fstab)
    _write_fstab(fstab_path, fstab_contents, plans)
    subprocess.run(["systemctl", "daemon-reload"], check=True, timeout=15)
    failures = 0
    for plan in plans:
        if plan.volume.mounted_at:
            # It is already mounted by this session (for example under /run/media).
            # The new fstab target will take effect cleanly on the next boot.
            continue
        result = subprocess.run(["mount", "--", plan.target], check=False, timeout=30)
        if result.returncode:
            failures += 1
            print(f"WARNING: could not mount {plan.target}; its nofail fstab entry remains for the next boot.", file=sys.stderr)
    print(f"Persistent data-volume setup complete: {len(plans) - failures}/{len(plans)} mounted now.")
    print("No partitioning, formatting, filesystem repair or file deletion was performed.")
    return 1 if failures else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="show eligible data-volume mounts without changes")
    mode.add_argument("--apply", action="store_true", help="add eligible data volumes to fstab and mount them")
    args = parser.parse_args()
    try:
        return run(apply=args.apply)
    except (OSError, ValueError, MountPlanError, subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
        print(f"Storage setup stopped: {exc}", file=sys.stderr)
        return 4


if __name__ == "__main__":
    raise SystemExit(main())
