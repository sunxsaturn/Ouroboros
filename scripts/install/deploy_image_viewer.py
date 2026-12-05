#!/usr/bin/env python3
"""Deploy Ouroboros Image Viewer and safe user-level image MIME defaults."""
from __future__ import annotations

import argparse
import os
import re
import shutil
import stat
import sys
import tempfile
from pathlib import Path

DESKTOP_ID = "ouroboros-image-viewer.desktop"
IMAGE_MIME_TYPES = (
    "image/bmp",
    "image/gif",
    "image/jpeg",
    "image/png",
    "image/svg+xml",
    "image/tiff",
    "image/webp",
    "image/avif",
    "image/heic",
    "image/heif",
    "image/jxl",
    "image/vnd.microsoft.icon",
    "image/x-icon",
)
MIME_LINE = "MimeType=" + ";".join(IMAGE_MIME_TYPES) + ";"
IMV_DEFAULT_OPTIONS = {
    "overlay": "true",
    "overlay_text": '"${imv_width} × ${imv_height} px"',
}
DESKTOP_ENTRY = f"""[Desktop Entry]
Type=Application
Name=Image Viewer
GenericName=Image Viewer
Comment=Browse images with Ouroboros
Exec=imv-dir %f
TryExec=imv-dir
Icon=image-x-generic
Terminal=false
StartupNotify=true
Categories=Graphics;Viewer;
{MIME_LINE}
"""


class ViewerError(RuntimeError):
    """A safe deployment or verification requirement was not met."""


def user_directories() -> tuple[Path, Path]:
    home = Path.home()
    config_home = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config"))
    data_home = Path(os.environ.get("XDG_DATA_HOME", home / ".local" / "share"))
    if not config_home.is_absolute() or not data_home.is_absolute():
        raise ViewerError("XDG_CONFIG_HOME and XDG_DATA_HOME must be absolute paths.")
    return config_home, data_home


def require_normal_user() -> None:
    if os.geteuid() == 0:
        raise ViewerError("Run Image Viewer deployment as the normal desktop user, never as root.")


def require_binaries() -> None:
    missing = [name for name in ("imv", "imv-dir") if shutil.which(name) is None]
    if missing:
        raise ViewerError("Required Image Viewer executable(s) are missing: " + ", ".join(missing))


def parse_default_applications(content: str) -> dict[str, str]:
    entries: dict[str, str] = {}
    active = False
    for line in content.splitlines():
        header = line.strip()
        if header.startswith("[") and header.endswith("]"):
            active = header == "[Default Applications]"
            continue
        if not active or not line.strip() or line.lstrip().startswith(("#", ";")) or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if value.strip():
            entries[key.strip()] = value.strip()
    return entries


def merge_default_applications(content: str) -> str:
    """Add only missing defaults; never replace a non-empty user choice."""
    lines = content.splitlines()
    section_start = next(
        (index for index, line in enumerate(lines) if line.strip() == "[Default Applications]"),
        None,
    )
    if section_start is None:
        prefix = content
        if prefix and not prefix.endswith("\n"):
            prefix += "\n"
        if prefix and not prefix.endswith("\n\n"):
            prefix += "\n"
        additions = [f"{mime}={DESKTOP_ID};" for mime in IMAGE_MIME_TYPES]
        return prefix + "[Default Applications]\n" + "\n".join(additions) + "\n"

    section_end = len(lines)
    for index in range(section_start + 1, len(lines)):
        header = lines[index].strip()
        if header.startswith("[") and header.endswith("]"):
            section_end = index
            break

    existing = parse_default_applications("\n".join(lines[section_start:section_end]))
    satisfied = {mime for mime in IMAGE_MIME_TYPES if existing.get(mime)}
    empty_lines: dict[str, int] = {}
    key_pattern = re.compile(r"^\s*([^#;\s][^=]*?)\s*=(.*)$")
    for index in range(section_start + 1, section_end):
        match = key_pattern.match(lines[index])
        if not match:
            continue
        key, value = match.group(1).strip(), match.group(2).strip()
        if key in IMAGE_MIME_TYPES and not value and key not in empty_lines:
            empty_lines[key] = index

    additions: list[str] = []
    for mime in IMAGE_MIME_TYPES:
        if mime in satisfied:
            continue
        if mime in empty_lines:
            lines[empty_lines[mime]] = f"{mime}={DESKTOP_ID};"
        else:
            additions.append(f"{mime}={DESKTOP_ID};")
    if additions:
        lines[section_end:section_end] = additions
    return "\n".join(lines) + ("\n" if content.endswith(("\n", "\r")) or additions or empty_lines else "")


def parse_imv_options(content: str) -> dict[str, str]:
    options: dict[str, str] = {}
    active = False
    for line in content.splitlines():
        header = line.strip()
        if header.startswith("[") and header.endswith("]"):
            active = header.lower() == "[options]"
            continue
        if not active or not line.strip() or line.lstrip().startswith(("#", ";")) or "=" not in line:
            continue
        key, value = line.split("=", 1)
        options[key.strip().lower()] = value.strip()
    return options


def merge_imv_options(content: str) -> str:
    """Add resolution overlay defaults without replacing explicit user options."""
    lines = content.splitlines()
    section_start = next(
        (index for index, line in enumerate(lines) if line.strip().lower() == "[options]"),
        None,
    )
    if section_start is None:
        prefix = content
        if prefix and not prefix.endswith("\\n"):
            prefix += "\\n"
        if prefix and not prefix.endswith("\\n\\n"):
            prefix += "\\n"
        entries = [f"{key} = {value}" for key, value in IMV_DEFAULT_OPTIONS.items()]
        return prefix + "[options]\\n" + "\\n".join(entries) + "\\n"

    section_end = len(lines)
    for index in range(section_start + 1, len(lines)):
        header = lines[index].strip()
        if header.startswith("[") and header.endswith("]"):
            section_end = index
            break

    existing = parse_imv_options("\\n".join(lines[section_start:section_end]))
    empty_lines: dict[str, int] = {}
    key_pattern = re.compile(r"^\\s*([^#;\\s][^=]*?)\\s*=(.*)$")
    for index in range(section_start + 1, section_end):
        match = key_pattern.match(lines[index])
        if match and not match.group(2).strip():
            empty_lines.setdefault(match.group(1).strip().lower(), index)

    additions: list[str] = []
    for key, value in IMV_DEFAULT_OPTIONS.items():
        if existing.get(key):
            continue
        if key in empty_lines:
            lines[empty_lines[key]] = f"{key} = {value}"
        else:
            additions.append(f"{key} = {value}")
    if additions:
        lines[section_end:section_end] = additions
    return "\\n".join(lines) + ("\\n" if content.endswith(("\\n", "\\r")) or additions or empty_lines else "")


def read_regular_file(path: Path) -> str:
    if path.is_symlink():
        raise ViewerError(f"Refusing to follow a symlink: {path}")
    if not path.exists():
        return ""
    if not path.is_file():
        raise ViewerError(f"Expected a regular file: {path}")
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise ViewerError(f"Could not read {path}: {exc}") from exc


def atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise ViewerError(f"Refusing to replace a symlink: {path}")
    if path.exists() and not path.is_file():
        raise ViewerError(f"Refusing to replace a non-regular file: {path}")
    mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
    fd, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    except Exception:
        try:
            temporary.unlink()
        except OSError:
            pass
        raise


def deploy(config_home: Path, data_home: Path) -> None:
    desktop_path = data_home / "applications" / DESKTOP_ID
    mimeapps_path = config_home / "mimeapps.list"
    old_desktop = read_regular_file(desktop_path)
    imv_config_path = config_home / "imv" / "config"
    old_mimeapps = read_regular_file(mimeapps_path)
    old_imv_config = read_regular_file(imv_config_path)
    new_mimeapps = merge_default_applications(old_mimeapps)
    new_imv_config = merge_imv_options(old_imv_config)

    if old_desktop != DESKTOP_ENTRY:
        atomic_write(desktop_path, DESKTOP_ENTRY)
    if new_mimeapps != old_mimeapps:
        atomic_write(mimeapps_path, new_mimeapps)
    if new_imv_config != old_imv_config:
        atomic_write(imv_config_path, new_imv_config)


def verify(config_home: Path, data_home: Path) -> None:
    desktop_path = data_home / "applications" / DESKTOP_ID
    mimeapps_path = config_home / "mimeapps.list"
    desktop = read_regular_file(desktop_path)
    if desktop != DESKTOP_ENTRY:
        raise ViewerError("The Ouroboros Image Viewer desktop launcher is missing or differs from the managed entry.")
    defaults = parse_default_applications(read_regular_file(mimeapps_path))
    missing = [mime for mime in IMAGE_MIME_TYPES if not defaults.get(mime)]
    if missing:
        raise ViewerError("User-level image MIME defaults are missing: " + ", ".join(missing))
    imv_options = parse_imv_options(read_regular_file(config_home / "imv" / "config"))
    missing_options = [key for key in IMV_DEFAULT_OPTIONS if not imv_options.get(key)]
    if missing_options:
        raise ViewerError("Image Viewer configuration is missing required options: " + ", ".join(missing_options))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="show the plan without changing files (default)")
    mode.add_argument("--apply", action="store_true", help="install the launcher and missing MIME defaults")
    mode.add_argument("--verify", action="store_true", help="verify the installed viewer integration")
    args = parser.parse_args()

    try:
        require_normal_user()
        config_home, data_home = user_directories()
        if args.verify:
            require_binaries()
            verify(config_home, data_home)
            print("PASS: imv, imv-dir, the Image Viewer launcher, resolution overlay and user image MIME defaults are ready.")
            return 0
        if not args.apply:
            print("PLAN ONLY — install the Ouroboros Image Viewer launcher, resolution overlay and missing image MIME defaults.")
            print("Existing non-empty user-selected image defaults and unrelated MIME associations will be preserved.")
            print(f"Managed image MIME types: {len(IMAGE_MIME_TYPES)}.")
            return 0

        require_binaries()
        deploy(config_home, data_home)
        verify(config_home, data_home)
        print("PASS: Ouroboros Image Viewer launcher and user image MIME defaults deployed.")
        return 0
    except (ViewerError, OSError, ValueError) as exc:
        print(f"IMAGE VIEWER DEPLOYMENT FAILED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
