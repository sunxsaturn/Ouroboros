#!/usr/bin/python3
"""Root-owned, narrowly scoped SDDM configuration helper invoked through Polkit.

This program is safe only when installed root-owned at /usr/libexec by the
Ouroboros installer. It never accepts a path to a config file or command.
"""
from __future__ import annotations

import base64
import configparser
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import stat
import subprocess
import sys
import tempfile

THEME_ROOT = Path("/usr/share/sddm/themes")
CURSOR_ROOT = Path("/usr/share/icons")
SDDM_CURSOR_ROOT = Path("/var/lib/sddm/ouroboros/icons")
FONT_LIST = Path("/usr/bin/fc-list")
CONF_PATH = Path("/etc/sddm.conf.d/90-ouroboros.conf")
BACKGROUND_ROOT = Path("/var/lib/sddm/ouroboros")
STATE_ROOT = Path("/var/lib/ouroboros/sddm-settings")
STATE_PATH = STATE_ROOT / "state.json"
BACKUP_ROOT = STATE_ROOT / "backups"
MAX_STATE_BYTES = 2 * 1024 * 1024
MAX_CONFIG_BYTES = 256 * 1024
MAX_IMAGE_BYTES = 20 * 1024 * 1024
NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")
FILE_RE = re.compile(r"[A-Za-z0-9_.-]{1,64}\Z")
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}


class Refusal(RuntimeError):
    pass


def fail(message: str) -> None:
    raise Refusal(message)


def _is_root_owned_directory(path: Path, mode: int) -> None:
    _safe_system_parent(path)
    if path.is_symlink():
        fail(f"Refusing symlink directory: {path}")
    path.mkdir(parents=True, exist_ok=True, mode=mode)
    info = path.stat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0:
        fail(f"Directory is not a root-owned directory: {path}")
    os.chmod(path, mode)


def _safe_system_parent(path: Path) -> None:
    current = Path(path.anchor)
    for component in path.parts[1:]:
        current = current / component
        if current.exists() and current.is_symlink():
            fail(f"Refusing symlink path component: {current}")


def _read_file(path: Path, limit: int = MAX_CONFIG_BYTES) -> tuple[bytes | None, int]:
    _safe_system_parent(path)
    if path.is_symlink():
        fail(f"Refusing symlink file: {path}")
    if not path.exists():
        return None, 0o644
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != 0:
        fail(f"Refusing non-regular or non-root-owned file: {path}")
    if info.st_size > limit:
        fail(f"File exceeds the configured size limit: {path.name}")
    return path.read_bytes(), stat.S_IMODE(info.st_mode)


def _atomic_write(path: Path, data: bytes, mode: int = 0o644) -> None:
    _safe_system_parent(path)
    if path.is_symlink():
        fail(f"Refusing to replace symlink: {path}")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        os.chown(temporary, 0, 0)
        os.replace(temporary, path)
        directory_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def _safe_theme(theme_name: object) -> tuple[Path, str, configparser.ConfigParser]:
    if not isinstance(theme_name, str) or not NAME_RE.fullmatch(theme_name):
        fail("Choose a valid installed SDDM theme.")
    _safe_system_parent(THEME_ROOT / theme_name)
    theme_dir = THEME_ROOT / theme_name
    if theme_dir.is_symlink() or not theme_dir.is_dir():
        fail("The selected SDDM theme is not an installed regular directory.")
    theme_info = theme_dir.stat()
    if theme_info.st_uid != 0 or theme_info.st_mode & 0o022:
        fail("The selected SDDM theme directory is not protected by root ownership.")
    metadata_path = theme_dir / "metadata.desktop"
    metadata_bytes, _ = _read_file(metadata_path, MAX_CONFIG_BYTES)
    if metadata_bytes is None:
        fail("The selected SDDM theme has no metadata.desktop.")
    metadata = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        metadata.read_string(metadata_bytes.decode("utf-8"))
    except (UnicodeError, configparser.Error) as exc:
        fail(f"The selected theme metadata is invalid: {exc}")
    if not metadata.has_section("SddmGreeterTheme"):
        fail("The selected theme metadata is incomplete.")
    config_name = metadata.get("SddmGreeterTheme", "ConfigFile", fallback="theme.conf")
    if not FILE_RE.fullmatch(config_name) or config_name in {".", ".."}:
        fail("The theme declares an unsafe configuration filename.")
    config_path = theme_dir / config_name
    config_bytes, _ = _read_file(config_path, MAX_CONFIG_BYTES)
    config = configparser.ConfigParser(interpolation=None, strict=False)
    if config_bytes is not None:
        try:
            config.read_string(config_bytes.decode("utf-8"))
        except (UnicodeError, configparser.Error) as exc:
            fail(f"The theme configuration is invalid: {exc}")
    return theme_dir, config_name, config


def _background_key(config: configparser.ConfigParser) -> tuple[str, str] | None:
    for section in config.sections():
        for option in config.options(section):
            if option.casefold() == "background":
                return section, option
    return None


def _validate_font(font: object) -> str:
    if not isinstance(font, str) or len(font) > 100 or any(ch in font for ch in "\r\n"):
        fail("The selected font name is invalid.")
    if not font:
        return ""
    if not FONT_LIST.is_file() or FONT_LIST.is_symlink():
        fail("Fontconfig is unavailable; a custom SDDM font cannot be applied.")
    result = subprocess.run(
        [str(FONT_LIST), "--format=%{family}\n"],
        stdin=subprocess.DEVNULL, capture_output=True, text=True,
        timeout=8, check=False, shell=False,
        env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
    )
    families = {part.strip() for line in result.stdout.splitlines() for part in line.split(",")}
    if result.returncode != 0 or font not in families:
        fail("The selected font is not installed.")
    return font


def _validate_cursor(cursor: object, uid: int) -> str:
    if not isinstance(cursor, str) or (cursor and not NAME_RE.fullmatch(cursor)):
        fail("The selected cursor theme is invalid.")
    if not cursor:
        return ""
    if cursor == "Ouroboros-Cursor":
        path = SDDM_CURSOR_ROOT / cursor
        if path.is_symlink() or not path.is_dir():
            fail("The wallpaper-synchronized Ouroboros cursor snapshot is not installed.")
        info = path.stat()
        if info.st_uid != uid or info.st_mode & 0o022:
            fail("The greeter cursor snapshot is not owned by the invoking desktop user.")
    else:
        path = CURSOR_ROOT / cursor
        if path.is_symlink() or not path.is_dir():
            fail("The selected cursor theme is not installed.")
        info = path.stat()
        if info.st_uid != 0 or info.st_mode & 0o022:
            fail("The selected cursor theme directory is not protected by root ownership.")
    _safe_system_parent(path / "index.theme")
    index = path / "index.theme"
    cursor_dir = path / "cursors"
    if index.is_symlink() or not index.is_file():
        fail("The selected cursor theme has no index.theme.")
    if cursor_dir.is_symlink() or not cursor_dir.is_dir():
        fail("The selected cursor theme has no regular XCursor payload.")
    return cursor


def _read_user_image(path_value: object, uid: int) -> tuple[bytes, str] | None:
    if path_value == "":
        return None
    if not isinstance(path_value, str) or len(path_value) > 4096:
        fail("The background image path is invalid.")
    path = Path(path_value)
    if not path.is_absolute() or path.suffix.casefold() not in IMAGE_SUFFIXES:
        fail("Background must be a PNG, JPEG or WebP image.")
    absolute = Path(os.path.abspath(path))
    # Current wallpapers may live on a mounted user data volume outside HOME.
    # Permit any direct, non-symlink path when the image itself is owned by the
    # invoking user; never resolve or follow links on the way to the file.
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current = current / part
        if current.is_symlink():
            fail("Background image paths cannot contain symlinks.")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(absolute, flags)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != uid:
            fail("Background image must be a regular file owned by the invoking user.")
        if info.st_size < 16 or info.st_size > MAX_IMAGE_BYTES:
            fail("Background image must be between 16 bytes and 20 MiB.")
        chunks = []
        remaining = MAX_IMAGE_BYTES + 1
        while remaining:
            chunk = os.read(fd, min(1024 * 1024, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        data = b"".join(chunks)
        after = os.fstat(fd)
        if (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns
        ):
            fail("Background image changed while being read.")
    finally:
        os.close(fd)
    suffix = path.suffix.casefold()
    valid = (
        (suffix == ".png" and data.startswith(b"\x89PNG\r\n\x1a\n"))
        or (suffix in {".jpg", ".jpeg"} and data.startswith(b"\xff\xd8\xff"))
        or (suffix == ".webp" and data.startswith(b"RIFF") and data[8:12] == b"WEBP")
    )
    if not valid:
        fail("Background file contents do not match the selected PNG/JPEG/WebP format.")
    return data, suffix


def _update_background_override(
    theme_dir: Path, config_name: str, section_name: str, key_name: str, background: str
) -> tuple[Path, bytes]:
    path = theme_dir / f"{config_name}.user"
    existing, _mode = _read_file(path, MAX_CONFIG_BYTES)
    text = existing.decode("utf-8") if existing is not None else ""
    lines = text.splitlines()
    section_pattern = re.compile(r"^\s*\[([^]]+)\]\s*(?:[;#].*)?$")
    key_pattern = re.compile(r"^(\s*)" + re.escape(key_name) + r"(\s*=\s*)(.*)$", re.IGNORECASE)
    start = None
    end = len(lines)
    for index, line in enumerate(lines):
        match = section_pattern.match(line)
        if not match:
            continue
        if start is not None:
            end = index
            break
        if match.group(1).strip().casefold() == section_name.casefold():
            start = index
    if start is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines.extend((f"[{section_name}]", f"{key_name}={background}"))
    else:
        replaced = False
        for index in range(start + 1, end):
            match = key_pattern.match(lines[index])
            if match:
                if replaced:
                    lines.pop(index)
                    end -= 1
                    break
                lines[index] = f"{match.group(1)}{key_name}={background}"
                replaced = True
        if not replaced:
            lines.insert(end, f"{key_name}={background}")
    return path, ("\n".join(lines).rstrip() + "\n").encode("utf-8")


def _state_load() -> dict:
    _is_root_owned_directory(STATE_ROOT, 0o700)
    data, _mode = _read_file(STATE_PATH, MAX_STATE_BYTES)
    if data is None:
        return {"schema": 1, "files": {}, "backgrounds": []}
    try:
        state = json.loads(data.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        fail(f"Saved SDDM recovery state is invalid: {exc}")
    if not isinstance(state, dict) or state.get("schema") != 1 or not isinstance(state.get("files"), dict):
        fail("Saved SDDM recovery state has an unsupported schema.")
    return state


def _validate_managed_target(path_value: str) -> Path:
    path = Path(path_value)
    if path == CONF_PATH:
        return path
    try:
        relative = path.relative_to(THEME_ROOT)
        if len(relative.parts) == 2 and NAME_RE.fullmatch(relative.parts[0]) and FILE_RE.fullmatch(relative.parts[1]):
            if relative.parts[1].endswith(".user"):
                theme_dir, config_name, _ = _safe_theme(relative.parts[0])
                if relative.parts[1] == f"{config_name}.user":
                    return path
    except (ValueError, Refusal):
        pass
    try:
        relative = path.relative_to(BACKGROUND_ROOT)
        if len(relative.parts) == 1 and relative.parts[0].startswith("background.") and relative.parts[0].rsplit(".", 1)[-1] in {"png", "jpg", "jpeg", "webp"}:
            return path
    except ValueError:
        pass
    fail("Recovery state references a path outside the SDDM settings allowlist.")


def _persist_state(state: dict) -> None:
    encoded = (json.dumps(state, sort_keys=True) + "\n").encode("utf-8")
    if len(encoded) > MAX_STATE_BYTES:
        fail("SDDM recovery state exceeded its safety limit.")
    _atomic_write(STATE_PATH, encoded, 0o600)


def _record_original(state: dict, path: Path) -> None:
    key = str(path)
    if key in state["files"]:
        return
    content, mode = _read_file(path, MAX_IMAGE_BYTES + 1)
    record = {"exists": content is not None, "mode": mode, "backup": ""}
    if content is not None:
        digest = hashlib.sha256(content).hexdigest()
        backup_name = f"original-{digest}.bin"
        backup_path = BACKUP_ROOT / backup_name
        if not backup_path.exists():
            _atomic_write(backup_path, content, 0o600)
        record["backup"] = backup_name
    state["files"][key] = record


def _history_backup(path: Path) -> None:
    content, _mode = _read_file(path, MAX_IMAGE_BYTES + 1)
    if content is None:
        return
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    digest = hashlib.sha256(str(path).encode()).hexdigest()[:12]
    backup = BACKUP_ROOT / f"{stamp}-{digest}.bak"
    _atomic_write(backup, content, 0o600)


def _snapshot_operation(paths: list[Path]) -> dict[Path, tuple[bytes | None, int]]:
    return {path: _read_file(path, MAX_IMAGE_BYTES + 1) for path in paths}


def _rollback_operation(snapshot: dict[Path, tuple[bytes | None, int]]) -> None:
    for path, (data, mode) in snapshot.items():
        if data is None:
            if path.exists() and not path.is_symlink():
                path.unlink()
        else:
            _atomic_write(path, data, mode)


def _theme_ini(theme: str, font: str, cursor: str, cursor_size: int) -> bytes:
    lines = ["[Theme]", f"Current={theme}"]
    if font:
        lines.append(f"Font={font}")
    if cursor:
        lines.append(f"CursorTheme={cursor}")
    lines.append(f"CursorSize={cursor_size}")
    return ("\n".join(lines) + "\n").encode("utf-8")


def apply(settings: dict, uid: int) -> str:
    expected = {"theme", "font", "cursor_theme", "cursor_size", "background"}
    if not isinstance(settings, dict) or set(settings) != expected:
        fail("Invalid SDDM settings request schema.")
    theme_name = settings["theme"]
    theme_dir, config_name, theme_config = _safe_theme(theme_name)
    font = _validate_font(settings["font"])
    cursor = _validate_cursor(settings["cursor_theme"], uid)
    size = settings["cursor_size"]
    if isinstance(size, bool) or not isinstance(size, int) or not 16 <= size <= 64:
        fail("Cursor size must be between 16 and 64.")
    image = _read_user_image(settings["background"], uid)
    theme_user_path = None
    theme_user_data = None
    background_path = None
    if image is not None:
        _is_root_owned_directory(BACKGROUND_ROOT, 0o755)
        key = _background_key(theme_config)
        if key is None:
            fail("This installed theme does not declare a background configuration key; no files were changed.")
        data, suffix = image
        background_path = BACKGROUND_ROOT / f"background{suffix}"
        theme_user_path, theme_user_data = _update_background_override(
            theme_dir, config_name, key[0], key[1], str(background_path)
        )

    state = _state_load()
    existing_backgrounds = [
        Path(value) for value in state.get("backgrounds", [])
        if isinstance(value, str)
    ]
    targets = [CONF_PATH]
    if theme_user_path is not None:
        targets.append(theme_user_path)
    if background_path is not None:
        targets.append(background_path)
    targets.extend(path for path in existing_backgrounds if path != background_path)
    for path in targets:
        _validate_managed_target(str(path))
    operation_snapshot = _snapshot_operation(targets)
    for path in targets:
        _record_original(state, path)
    _is_root_owned_directory(BACKUP_ROOT, 0o700)
    for path in targets:
        _history_backup(path)
    _persist_state(state)
    try:
        _atomic_write(CONF_PATH, _theme_ini(theme_name, font, cursor, size), 0o644)
        if theme_user_path is not None and theme_user_data is not None and background_path is not None:
            _atomic_write(theme_user_path, theme_user_data, 0o644)
            _atomic_write(background_path, image[0], 0o644)
        for old_path in existing_backgrounds:
            if old_path != background_path and old_path.exists():
                old_path.unlink()
        state["backgrounds"] = [str(background_path)] if background_path is not None else []
        # Record last managed digests so Restore refuses to overwrite later manual edits.
        for path in targets:
            if path.exists():
                data, _ = _read_file(path, MAX_IMAGE_BYTES + 1)
                state["files"][str(path)]["last_sha256"] = hashlib.sha256(data or b"").hexdigest()
            else:
                state["files"][str(path)]["last_sha256"] = ""
        _persist_state(state)
    except Exception:
        _rollback_operation(operation_snapshot)
        raise
    return "Saved the SDDM drop-in and backups. The login screen will use these settings the next time its greeter starts; SDDM was not restarted."


def restore() -> str:
    if not STATE_PATH.exists():
        return "No Ouroboros SDDM changes are currently recorded."
    state = _state_load()
    records = state["files"]
    targets: dict[Path, dict] = {}
    for value, record in records.items():
        path = _validate_managed_target(value)
        if not isinstance(record, dict) or set(record) - {"exists", "mode", "backup", "last_sha256"}:
            fail("Saved SDDM recovery state contains an invalid file record.")
        if path.exists():
            current, _mode = _read_file(path, MAX_IMAGE_BYTES + 1)
            expected = str(record.get("last_sha256", ""))
            if expected and hashlib.sha256(current or b"").hexdigest() != expected:
                fail(f"{path.name} changed outside Ouroboros; restore stopped without replacing it.")
        targets[path] = record
    operation_snapshot = _snapshot_operation(list(targets))
    _is_root_owned_directory(BACKUP_ROOT, 0o700)
    for path in targets:
        _history_backup(path)
    try:
        for path, record in targets.items():
            if record.get("exists"):
                name = record.get("backup")
                if not isinstance(name, str) or not re.fullmatch(r"original-[0-9a-f]{64}\.bin", name):
                    fail("Saved baseline backup reference is invalid.")
                backup = BACKUP_ROOT / name
                data, _ = _read_file(backup, MAX_IMAGE_BYTES + 1)
                if data is None:
                    fail(f"Original backup is missing for {path.name}.")
                _atomic_write(path, data, int(record.get("mode", 0o644)))
            elif path.exists():
                path.unlink()
        STATE_PATH.unlink()
    except Exception:
        _rollback_operation(operation_snapshot)
        raise
    return "Restored the original SDDM settings and preserved dated recovery backups. SDDM was not restarted."


def main() -> int:
    try:
        if os.geteuid() != 0:
            fail("This helper must be run through the installed Polkit action.")
        if len(sys.argv) != 2 or sys.argv[1] not in {"apply", "restore"}:
            fail("Usage: ouroboros-sddm-settings {apply|restore}")
        raw_uid = os.environ.get("PKEXEC_UID", "")
        if not raw_uid.isdigit():
            fail("Polkit did not provide an invoking user identity.")
        uid = int(raw_uid)
        if uid == 0:
            fail("Root is not a supported invoking desktop identity.")
        if pwd.getpwuid(uid).pw_uid != uid:
            fail("The invoking user identity is invalid.")
        if sys.argv[1] == "apply":
            raw = sys.stdin.read(16 * 1024 + 1)
            if len(raw) > 16 * 1024:
                fail("Settings request is oversized.")
            request = json.loads(raw)
            result = apply(request, uid)
        else:
            if sys.stdin.read(1):
                fail("Restore does not accept request data.")
            result = restore()
        print(result)
        return 0
    except (Refusal, OSError, ValueError, KeyError, json.JSONDecodeError, subprocess.SubprocessError) as exc:
        print(f"Ouroboros SDDM: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
