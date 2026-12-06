#!/usr/bin/env python3
"""Deploy the single Ouroboros Arcana icon and dragon-talon cursor themes."""
from __future__ import annotations

import base64
import binascii
import io
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib
from datetime import datetime, timezone
from typing import Callable, Sequence

ICON_THEME = "Ouroboros-Arcana"
CURSOR_THEME = "Ouroboros-Cursor"
CURSOR_SIZE = 24
CURSOR_PNG_PAYLOAD = "brand/cursors/xcursor-png-payload.zip.b64"
ICON_FILES = (
    "firefox.svg", "easyeffects.svg", "qpwgraph.svg", "guitarix.svg", "calf.svg",
    "steam.svg", "prismlauncher.svg", "org.prismlauncher.PrismLauncher.svg",
    "heroic.svg", "com.heroicgameslauncher.hgl.svg",
    "discord.svg", "com.discordapp.Discord.svg",
    "spotify.svg", "spotify-launcher.svg", "com.spotify.Client.svg",
    "whatsie.svg", "com.ktechpit.whatsie.svg", "reaper.svg", "hyprshot.svg",
    "thunar.svg", "org.xfce.thunar.svg", "utilities-terminal.svg", "fuzzel.svg",
    "ouroboros-settings.svg", "org.archhyprland.Settings.svg",
    "ouroboros-power.svg", "org.archhyprland.PowerMenu.svg",
    "ouroboros-wallpaper.svg", "org.archhyprland.Wallpaper.svg",
    "ouroboros-image-viewer.svg", "org.ouroboros.ImageViewer.svg",
    "ouroboros-control-center.svg", "org.archhyprland.ControlCenter.svg",
    "ouroboros-crest.svg", "preferences-system.svg", "system-shutdown.svg",
    "preferences-desktop-wallpaper.svg", "image-x-generic.svg",
    "kitty.svg", "calf-plugins.svg", "com.github.wwmm.easyeffects.svg",
    "org.rncbc.qpwgraph.svg", "spotify-client.svg",
)
CURSOR_SOURCES = (
    "pointer", "hand", "text", "busy", "crosshair", "move",
    "grab", "grabbed", "resize_ew", "resize_ns", "resize_diag", "resize_anti", "forbidden",
)
# XCursor shape name -> (source image, hotspot x, hotspot y).
XCURSOR_MAP = {
    "left_ptr": ("pointer", 7, 4), "default": ("pointer", 7, 4), "arrow": ("pointer", 7, 4),
    "hand2": ("hand", 29, 10), "pointer": ("hand", 29, 10), "pointing_hand": ("hand", 29, 10),
    "text": ("text", 31, 31), "xterm": ("text", 31, 31), "ibeam": ("text", 31, 31),
    "wait": ("busy", 32, 32), "watch": ("busy", 32, 32), "progress": ("busy", 32, 32),
    "crosshair": ("crosshair", 32, 32),
    "move": ("move", 32, 32), "fleur": ("move", 32, 32), "size_all": ("move", 32, 32),
    "grab": ("grab", 30, 27), "openhand": ("grab", 30, 27),
    "grabbing": ("grabbed", 30, 27), "closedhand": ("grabbed", 30, 27),
    "ew-resize": ("resize_ew", 32, 32), "size_hor": ("resize_ew", 32, 32), "col-resize": ("resize_ew", 32, 32),
    "ns-resize": ("resize_ns", 32, 32), "size_ver": ("resize_ns", 32, 32), "row-resize": ("resize_ns", 32, 32),
    "nwse-resize": ("resize_diag", 32, 32), "nesw-resize": ("resize_anti", 32, 32),
    "size_fdiag": ("resize_diag", 32, 32), "size_bdiag": ("resize_anti", 32, 32),
    "not-allowed": ("forbidden", 32, 32), "no-drop": ("forbidden", 32, 32),
}
# Hyprcursor shape directory -> (source, overridden names, normalized hotspot).
HYPRCURSOR_MAP = {
    "left_ptr": ("pointer", ("default", "arrow", "left_ptr"), (0.1094, 0.0625)),
    "hand": ("hand", ("pointer", "hand2", "pointing_hand"), (0.4531, 0.1563)),
    "text": ("text", ("text", "xterm", "ibeam"), (0.5, 0.5)),
    "wait": ("busy", ("wait", "watch"), (0.5, 0.5)),
    "progress": ("busy", ("progress",), (0.5, 0.5)),
    "crosshair": ("crosshair", ("crosshair",), (0.5, 0.5)),
    "move": ("move", ("move", "fleur", "size_all"), (0.5, 0.5)),
    "grab": ("grab", ("grab", "openhand"), (0.4688, 0.4219)),
    "grabbing": ("grabbed", ("grabbing", "closedhand"), (0.4688, 0.4219)),
    "ew-resize": ("resize_ew", ("ew-resize", "size_hor", "col-resize"), (0.5, 0.5)),
    "ns-resize": ("resize_ns", ("ns-resize", "size_ver", "row-resize"), (0.5, 0.5)),
    "nwse-resize": ("resize_diag", ("nwse-resize", "size_fdiag"), (0.5, 0.5)),
    "nesw-resize": ("resize_anti", ("nesw-resize", "size_bdiag"), (0.5, 0.5)),
    "not-allowed": ("forbidden", ("not-allowed", "no-drop"), (0.5, 0.5)),
}
SOURCE_FILES = (
    "brand/crest.svg",
    "brand/icons/index.theme",
    "brand/icons/scalable/apps/firefox.svg",
    "brand/icons/scalable/apps/easyeffects.svg",
    "brand/icons/scalable/apps/qpwgraph.svg",
    "brand/icons/scalable/apps/guitarix.svg",
    "brand/icons/scalable/apps/calf.svg",
    "brand/icons/scalable/apps/steam.svg",
    "brand/icons/scalable/apps/prismlauncher.svg",
    "brand/icons/scalable/apps/org.prismlauncher.PrismLauncher.svg",
    "brand/icons/scalable/apps/heroic.svg",
    "brand/icons/scalable/apps/com.heroicgameslauncher.hgl.svg",
    "brand/icons/scalable/apps/discord.svg",
    "brand/icons/scalable/apps/com.discordapp.Discord.svg",
    "brand/icons/scalable/apps/spotify.svg",
    "brand/icons/scalable/apps/spotify-launcher.svg",
    "brand/icons/scalable/apps/com.spotify.Client.svg",
    "brand/icons/scalable/apps/whatsie.svg",
    "brand/icons/scalable/apps/com.ktechpit.whatsie.svg",
    "brand/icons/scalable/apps/reaper.svg",
    "brand/icons/scalable/apps/hyprshot.svg",
    "brand/icons/scalable/apps/thunar.svg",
    "brand/icons/scalable/apps/org.xfce.thunar.svg",
    "brand/icons/scalable/apps/utilities-terminal.svg",
    "brand/icons/scalable/apps/fuzzel.svg",
    "brand/icons/scalable/apps/ouroboros-settings.svg",
    "brand/icons/scalable/apps/org.archhyprland.Settings.svg",
    "brand/icons/scalable/apps/ouroboros-power.svg",
    "brand/icons/scalable/apps/org.archhyprland.PowerMenu.svg",
    "brand/icons/scalable/apps/ouroboros-wallpaper.svg",
    "brand/icons/scalable/apps/org.archhyprland.Wallpaper.svg",
    "brand/icons/scalable/apps/ouroboros-image-viewer.svg",
    "brand/icons/scalable/apps/org.ouroboros.ImageViewer.svg",
    "brand/icons/scalable/apps/ouroboros-control-center.svg",
    "brand/icons/scalable/apps/org.archhyprland.ControlCenter.svg",
    "brand/icons/scalable/apps/ouroboros-crest.svg",
    "brand/icons/scalable/apps/preferences-system.svg",
    "brand/icons/scalable/apps/system-shutdown.svg",
    "brand/icons/scalable/apps/preferences-desktop-wallpaper.svg",
    "brand/icons/scalable/apps/image-x-generic.svg",
    "brand/icons/scalable/apps/kitty.svg",
    "brand/icons/scalable/apps/calf-plugins.svg",
    "brand/icons/scalable/apps/com.github.wwmm.easyeffects.svg",
    "brand/icons/scalable/apps/org.rncbc.qpwgraph.svg",
    "brand/icons/scalable/apps/spotify-client.svg",
    "brand/cursors/index.theme",
    "brand/cursors/manifest.hl",
    CURSOR_PNG_PAYLOAD,
    "brand/cursors/source/pointer.svg",
    "brand/cursors/source/hand.svg",
    "brand/cursors/source/text.svg",
    "brand/cursors/source/busy.svg",
    "brand/cursors/source/crosshair.svg",
    "brand/cursors/source/move.svg",
    "brand/cursors/source/grab.svg",
    "brand/cursors/source/grabbed.svg",
    "brand/cursors/source/resize_ew.svg",
    "brand/cursors/source/resize_ns.svg",
    "brand/cursors/source/resize_diag.svg",
    "brand/cursors/source/resize_anti.svg",
    "brand/cursors/source/forbidden.svg",
)

Runner = Callable[..., subprocess.CompletedProcess[str]]


class DeploymentError(RuntimeError):
    """A theme asset or user configuration could not be safely deployed."""


def _home() -> Path:
    try:
        return Path.home().resolve(strict=True)
    except OSError as exc:
        raise DeploymentError("The desktop user's home directory is unavailable.") from exc


def _safe_path(path: Path, home: Path) -> Path:
    absolute = Path(os.path.abspath(os.fspath(path)))
    if absolute == home or home not in absolute.parents:
        raise DeploymentError("A theme path must remain inside the desktop user's home.")
    current = home
    for component in absolute.relative_to(home).parts:
        current = current / component
        if current.is_symlink():
            raise DeploymentError(f"Refusing a symlink in a theme path: {current}")
        if current.exists() and current != absolute and not current.is_dir():
            raise DeploymentError(f"A theme path component is not a directory: {current}")
    if absolute.resolve(strict=False) == home or home not in absolute.resolve(strict=False).parents:
        raise DeploymentError("A theme path resolves outside the desktop user's home.")
    return absolute


def _source_bytes(root: Path, relative: str) -> bytes:
    path = root / relative
    try:
        info = path.lstat()
        if path.is_symlink() or not path.is_file() or info.st_size <= 0:
            raise DeploymentError(f"A theme source is not a non-empty regular file: {relative}")
        data = path.read_bytes()
    except OSError as exc:
        raise DeploymentError(f"A required theme source is unavailable: {relative}") from exc
    if b"\0" in data:
        raise DeploymentError(f"A theme source contains binary data: {relative}")
    try:
        data.decode("utf-8")
    except UnicodeError as exc:
        raise DeploymentError(f"A theme source is not valid UTF-8: {relative}") from exc
    return data


def _run(argv: Sequence[str], *, runner: Runner = subprocess.run, timeout: float = 12.0) -> str:
    try:
        result = runner(
            list(argv), stdin=subprocess.DEVNULL, capture_output=True, text=True,
            timeout=timeout, check=False, shell=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise DeploymentError(f"Could not run {argv[0]}: {exc}") from exc
    if result.returncode != 0:
        detail = " ".join((result.stderr or result.stdout or "command failed").split())[:240]
        raise DeploymentError(f"{argv[0]} failed: {detail}")
    return result.stdout


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _replace_tree(staging: Path, target: Path) -> Path | None:
    backup = None
    if target.exists() or target.is_symlink():
        if target.is_symlink() or not target.is_dir():
            raise DeploymentError(f"Refusing to replace a non-directory theme target: {target}")
        backup = target.with_name(f"{target.name}.backup.{_stamp()}")
        suffix = 0
        while backup.exists() or backup.is_symlink():
            suffix += 1
            backup = target.with_name(f"{target.name}.backup.{_stamp()}.{suffix}")
        os.replace(target, backup)
    try:
        os.replace(staging, target)
    except OSError:
        if backup is not None and backup.exists() and not target.exists():
            os.replace(backup, target)
        raise
    return backup


def _build_icon_theme(root: Path, stage: Path) -> None:
    (stage / "scalable" / "apps").mkdir(parents=True, mode=0o755)
    (stage / "index.theme").write_bytes(_source_bytes(root, "brand/icons/index.theme"))
    for name in ICON_FILES:
        (stage / "scalable" / "apps" / name).write_bytes(
            _source_bytes(root, f"brand/icons/scalable/apps/{name}")
        )


def _paeth_predictor(left: int, above: int, upper_left: int) -> int:
    estimate = left + above - upper_left
    distances = (
        abs(estimate - left),
        abs(estimate - above),
        abs(estimate - upper_left),
    )
    if distances[0] <= distances[1] and distances[0] <= distances[2]:
        return left
    if distances[1] <= distances[2]:
        return above
    return upper_left


def _decode_png_rgba(data: bytes) -> tuple[int, int, list[tuple[int, int, int, int]]]:
    """Decode the small non-interlaced PNGs in the packaged cursor payload."""
    signature = b"\\x89PNG\\r\\n\\x1a\\n"
    if not data.startswith(signature):
        raise DeploymentError("The packaged XCursor image has an invalid PNG signature.")
    offset = len(signature)
    compressed: list[bytes] = []
    palette: bytes | None = None
    transparency: bytes = b""
    header: tuple[int, int, int, int, int, int, int] | None = None
    while offset + 12 <= len(data):
        length = struct.unpack(">I", data[offset:offset + 4])[0]
        chunk_type = data[offset + 4:offset + 8]
        chunk_start = offset + 8
        chunk_end = chunk_start + length
        if chunk_end + 4 > len(data):
            raise DeploymentError("The packaged XCursor PNG contains a truncated chunk.")
        chunk = data[chunk_start:chunk_end]
        if chunk_type == b"IHDR":
            if length != 13:
                raise DeploymentError("The packaged XCursor PNG has an invalid header.")
            header = struct.unpack(">IIBBBBB", chunk)
        elif chunk_type == b"IDAT":
            compressed.append(chunk)
        elif chunk_type == b"PLTE":
            palette = chunk
        elif chunk_type == b"tRNS":
            transparency = chunk
        elif chunk_type == b"IEND":
            break
        offset = chunk_end + 4

    if header is None or not compressed:
        raise DeploymentError("The packaged XCursor PNG is missing image data.")
    width, height, depth, color_type, compression, filter_method, interlace = header
    if (
        width not in (24, 48) or height != width or depth != 8
        or compression != 0 or filter_method != 0 or interlace != 0
        or color_type not in (2, 3, 6)
    ):
        raise DeploymentError("The packaged XCursor PNG has an unsupported image format.")
    bytes_per_pixel = {2: 3, 3: 1, 6: 4}[color_type]
    stride = width * bytes_per_pixel
    try:
        raw = zlib.decompress(b"".join(compressed))
    except zlib.error as exc:
        raise DeploymentError("The packaged XCursor PNG data could not be decompressed.") from exc
    if len(raw) != height * (stride + 1):
        raise DeploymentError("The packaged XCursor PNG has an invalid scanline length.")

    pixels = bytearray(height * stride)
    cursor = 0
    for row in range(height):
        filter_type = raw[cursor]
        cursor += 1
        scanline = bytearray(raw[cursor:cursor + stride])
        cursor += stride
        previous = pixels[(row - 1) * stride:row * stride] if row else None
        for index in range(stride):
            left = scanline[index - bytes_per_pixel] if index >= bytes_per_pixel else 0
            above = previous[index] if previous is not None else 0
            upper_left = (
                previous[index - bytes_per_pixel]
                if previous is not None and index >= bytes_per_pixel else 0
            )
            if filter_type == 0:
                predictor = 0
            elif filter_type == 1:
                predictor = left
            elif filter_type == 2:
                predictor = above
            elif filter_type == 3:
                predictor = (left + above) // 2
            elif filter_type == 4:
                predictor = _paeth_predictor(left, above, upper_left)
            else:
                raise DeploymentError("The packaged XCursor PNG uses an unknown row filter.")
            scanline[index] = (scanline[index] + predictor) & 0xFF
        pixels[row * stride:(row + 1) * stride] = scanline

    rgba: list[tuple[int, int, int, int]] = []
    if color_type == 6:
        rgba = [tuple(pixels[i:i + 4]) for i in range(0, len(pixels), 4)]
    elif color_type == 2:
        rgba = [
            (pixels[i], pixels[i + 1], pixels[i + 2], 255)
            for i in range(0, len(pixels), 3)
        ]
    else:
        if palette is None or len(palette) % 3:
            raise DeploymentError("The packaged indexed XCursor PNG has no valid palette.")
        colors = [tuple(palette[i:i + 3]) for i in range(0, len(palette), 3)]
        for palette_index in pixels:
            if palette_index >= len(colors):
                raise DeploymentError("The packaged indexed XCursor PNG references a missing color.")
            red, green, blue = colors[palette_index]
            alpha = transparency[palette_index] if palette_index < len(transparency) else 255
            rgba.append((red, green, blue, alpha))
    return width, height, rgba


def _load_cursor_pngs(root: Path) -> dict[tuple[str, int], tuple[int, int, list[tuple[int, int, int, int]]]]:
    encoded = _source_bytes(root, CURSOR_PNG_PAYLOAD).strip()
    try:
        payload = base64.b64decode(encoded, validate=True)
        archive = zipfile.ZipFile(io.BytesIO(payload), mode="r")
    except (binascii.Error, zipfile.BadZipFile, ValueError) as exc:
        raise DeploymentError("The bundled XCursor PNG payload is invalid.") from exc

    expected = {f"{name}-{size}.png" for name in CURSOR_SOURCES for size in (24, 48)}
    result: dict[tuple[str, int], tuple[int, int, list[tuple[int, int, int, int]]]] = {}
    try:
        entries = archive.infolist()
        names = [entry.filename for entry in entries]
        if len(names) != len(expected) or set(names) != expected:
            raise DeploymentError("The bundled XCursor payload has a missing, duplicate or unexpected image.")
        total_size = 0
        for entry in entries:
            if (
                entry.is_dir() or "/" in entry.filename or "\\\\" in entry.filename
                or entry.file_size <= 0 or entry.file_size > 64_000
            ):
                raise DeploymentError("The bundled XCursor payload contains an unsafe archive entry.")
            total_size += entry.file_size
            if total_size > 2_000_000:
                raise DeploymentError("The bundled XCursor payload exceeds its size limit.")
            stem, suffix = entry.filename[:-4].rsplit("-", 1)
            size = int(suffix)
            width, height, rgba = _decode_png_rgba(archive.read(entry))
            if width != size or height != size:
                raise DeploymentError("An XCursor source image does not match its declared size.")
            result[(stem, size)] = (width, height, rgba)
    finally:
        archive.close()
    return result


def _xcursor_blob(
    source: str,
    hotspot_x: int,
    hotspot_y: int,
    pngs: dict[tuple[str, int], tuple[int, int, list[tuple[int, int, int, int]]]],
) -> bytes:
    image_type = 0xFFFD0002
    chunks: list[tuple[int, bytes]] = []
    for size in (24, 48):
        width, height, rgba = pngs[(source, size)]
        xhot = round(hotspot_x * size / 64)
        yhot = round(hotspot_y * size / 64)
        if not (0 <= xhot < width and 0 <= yhot < height):
            raise DeploymentError("An XCursor hotspot lies outside its image.")
        packed_pixels = bytearray()
        for red, green, blue, alpha in rgba:
            packed_pixels.extend(struct.pack("<I", (alpha << 24) | (red << 16) | (green << 8) | blue))
        image_chunk = (
            struct.pack("<9I", 36, image_type, size, 1, width, height, xhot, yhot, 0)
            + packed_pixels
        )
        chunks.append((size, image_chunk))

    header_length = 16
    table_length = 12 * len(chunks)
    next_offset = header_length + table_length
    table = bytearray()
    payload = bytearray()
    for size, chunk in chunks:
        table.extend(struct.pack("<3I", image_type, size, next_offset))
        payload.extend(chunk)
        next_offset += len(chunk)
    header = struct.pack("<4I", 0x72756358, header_length, 0x00010000, len(chunks))
    result = header + table + payload
    _validate_xcursor_blob(result)
    return result


def _validate_xcursor_blob(data: bytes) -> None:
    if len(data) < 40 or data[:4] != b"Xcur":
        raise DeploymentError("A generated XCursor file has an invalid header.")
    magic, header_length, version, count = struct.unpack("<4I", data[:16])
    if (magic, header_length, version, count) != (0x72756358, 16, 0x00010000, 2):
        raise DeploymentError("A generated XCursor file has unsupported metadata.")
    seen_sizes: set[int] = set()
    for index in range(count):
        entry_start = 16 + index * 12
        chunk_type, nominal_size, position = struct.unpack("<3I", data[entry_start:entry_start + 12])
        if chunk_type != 0xFFFD0002 or nominal_size not in (24, 48) or position + 36 > len(data):
            raise DeploymentError("A generated XCursor file contains an invalid image table.")
        chunk = struct.unpack("<9I", data[position:position + 36])
        header, actual_type, subtype, image_version, width, height, hotspot_x, hotspot_y, _delay = chunk
        expected_end = position + 36 + width * height * 4
        if (
            header != 36 or actual_type != chunk_type or subtype != nominal_size
            or image_version != 1 or width != nominal_size or height != nominal_size
            or hotspot_x >= width or hotspot_y >= height or expected_end > len(data)
        ):
            raise DeploymentError("A generated XCursor file contains an invalid image chunk.")
        seen_sizes.add(nominal_size)
    if seen_sizes != {24, 48}:
        raise DeploymentError("A generated XCursor file is missing a required scale.")

def _build_cursor_theme(root: Path, stage: Path) -> None:
    (stage / "cursors").mkdir(parents=True, mode=0o755)
    (stage / "hyprcursors").mkdir(parents=True, mode=0o755)
    (stage / "index.theme").write_bytes(_source_bytes(root, "brand/cursors/index.theme"))
    (stage / "manifest.hl").write_bytes(_source_bytes(root, "brand/cursors/manifest.hl"))
    source_images = {
        name: _source_bytes(root, f"brand/cursors/source/{name}.svg")
        for name in CURSOR_SOURCES
    }
    pngs = _load_cursor_pngs(root)
    for cursor_name, (source_name, xhot, yhot) in XCURSOR_MAP.items():
        (stage / "cursors" / cursor_name).write_bytes(
            _xcursor_blob(source_name, xhot, yhot, pngs)
        )

    for cursor_name, (source_name, aliases, hotspot) in HYPRCURSOR_MAP.items():
        directory = stage / "hyprcursors" / cursor_name
        directory.mkdir(parents=True, mode=0o755)
        (directory / "image.svg").write_bytes(source_images[source_name])
        overrides = "\n".join(f"define_override = {name}" for name in aliases)
        meta = (
            "resize_algorithm = bilinear\n"
            f"hotspot_x = {hotspot[0]:.4f}\n"
            f"hotspot_y = {hotspot[1]:.4f}\n"
            f"{overrides}\n"
            "define_size = 64, image.svg\n"
        )
        (directory / "meta.hl").write_text(meta, encoding="utf-8")


def _merge_ini_setting(existing: bytes | None, section: str, key: str, value: str) -> bytes:
    try:
        lines = existing.decode("utf-8").splitlines() if existing is not None else []
    except UnicodeError as exc:
        raise DeploymentError("An existing GTK/Qt preferences file is not valid UTF-8.") from exc
    section_start = next((i for i, line in enumerate(lines) if line.strip().casefold() == f"[{section}]".casefold()), None)
    if section_start is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines.extend((f"[{section}]", f"{key}={value}"))
        return ("\n".join(lines).rstrip() + "\n").encode("utf-8")
    section_end = next(
        (i for i in range(section_start + 1, len(lines))
         if lines[i].strip().startswith("[") and lines[i].strip().endswith("]")),
        len(lines),
    )
    output: list[str] = []
    inserted = False
    for line in lines[section_start + 1:section_end]:
        name, separator, _old = line.partition("=")
        if separator and name.strip() == key:
            if not inserted:
                output.append(f"{key}={value}")
                inserted = True
        else:
            output.append(line)
    if not inserted:
        output.append(f"{key}={value}")
    lines[section_start + 1:section_end] = output
    return ("\n".join(lines).rstrip() + "\n").encode("utf-8")


def _atomic_write(path: Path, payload: bytes, home: Path) -> Path | None:
    path = _safe_path(path, home)
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise DeploymentError(f"Refusing to replace an unsafe settings file: {path.name}")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
    backup = None
    if path.exists():
        backup = path.with_name(f"{path.name}.backup.{_stamp()}")
        suffix = 0
        while backup.exists() or backup.is_symlink():
            suffix += 1
            backup = path.with_name(f"{path.name}.backup.{_stamp()}.{suffix}")
        shutil.copy2(path, backup)
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(name, 0o600)
        os.replace(name, path)
    finally:
        try:
            os.unlink(name)
        except FileNotFoundError:
            pass
    return backup


def _configure_gsettings(runner: Runner) -> bool:
    gsettings = shutil.which("gsettings", path="/usr/bin:/bin")
    if not gsettings or not (os.environ.get("DBUS_SESSION_BUS_ADDRESS") or os.environ.get("XDG_RUNTIME_DIR")):
        return False
    try:
        keys = set(_run([gsettings, "list-keys", "org.gnome.desktop.interface"], runner=runner).split())
        for key, value in (
            ("icon-theme", ICON_THEME),
            ("cursor-theme", CURSOR_THEME),
            ("cursor-size", str(CURSOR_SIZE)),
        ):
            if key in keys:
                _run([gsettings, "set", "org.gnome.desktop.interface", key, value], runner=runner)
        return True
    except DeploymentError:
        # GTK settings.ini and the XCursor/Hyprcursor environment variables remain
        # in place as a deterministic fallback when the session bus is unavailable.
        return False


def _grant_flatpak_theme_access(icons_root: Path, legacy_icons_root: Path, runner: Runner) -> bool:
    flatpak = shutil.which("flatpak", path="/usr/bin:/bin")
    if not flatpak:
        return False
    # Flatpak uses an app-private XDG_DATA_HOME. Grant read-only access to the
    # legacy icon root, which contains only the two Ouroboros themes plus any
    # user-supplied icon assets already stored there.
    _run([
        flatpak, "override", "--user",
        f"--filesystem={legacy_icons_root}:ro",
    ], runner=runner)
    return True


def deploy(root: Path, home: Path, *, runner: Runner = subprocess.run) -> dict[str, Path]:
    if os.geteuid() == 0:
        raise DeploymentError("Run theme deployment as the normal desktop user, never as root.")
    home = home.resolve(strict=True)
    data_value = os.environ.get("XDG_DATA_HOME")
    data_home = Path(data_value) if data_value else home / ".local" / "share"
    if not data_home.is_absolute():
        raise DeploymentError("XDG_DATA_HOME must be an absolute path.")
    data_home = _safe_path(data_home, home)
    icons_root = _safe_path(data_home / "icons", home)
    legacy_icons_root = _safe_path(home / ".icons", home)
    icons_root.mkdir(parents=True, exist_ok=True, mode=0o755)
    legacy_icons_root.mkdir(parents=True, exist_ok=True, mode=0o755)

    staged: list[tuple[Path, Path]] = []
    backups: dict[str, Path] = {}
    installed_trees: list[tuple[Path, Path | None]] = []
    changed_files: list[tuple[Path, Path | None]] = []
    try:
        for name, builder in (
            (ICON_THEME, lambda stage: _build_icon_theme(root, stage)),
            (CURSOR_THEME, lambda stage: _build_cursor_theme(root, stage)),
        ):
            target = _safe_path(icons_root / name, home)
            stage = Path(tempfile.mkdtemp(prefix=f".{name}-", dir=icons_root))
            staged.append((stage, target))
            builder(stage)

            # Mirror the same single theme in the legacy icon search root.
            # This is required by XCursor and by Flatpak GTK applications.
            legacy_target = _safe_path(legacy_icons_root / name, home)
            legacy_stage = Path(tempfile.mkdtemp(prefix=f".{name}-", dir=legacy_icons_root))
            shutil.rmtree(legacy_stage)
            shutil.copytree(stage, legacy_stage)
            staged.append((legacy_stage, legacy_target))

        for stage, target in staged:
            backup = _replace_tree(stage, target)
            installed_trees.append((target, backup))
            if backup is not None:
                backups[target.name] = backup

        config_value = os.environ.get("XDG_CONFIG_HOME")
        config_home = Path(config_value) if config_value else home / ".config"
        if not config_home.is_absolute():
            raise DeploymentError("XDG_CONFIG_HOME must be an absolute path.")
        config_home = _safe_path(config_home, home)
        for gtk_version in ("gtk-3.0", "gtk-4.0"):
            path = _safe_path(config_home / gtk_version / "settings.ini", home)
            for key, value in (
                ("gtk-icon-theme-name", ICON_THEME),
                ("gtk-cursor-theme-name", CURSOR_THEME),
                ("gtk-cursor-theme-size", str(CURSOR_SIZE)),
            ):
                existing = path.read_bytes() if path.is_file() else None
                payload = _merge_ini_setting(existing, "Settings", key, value)
                backup = _atomic_write(path, payload, home)
                changed_files.append((path, backup))
                if backup is not None:
                    backups[f"{gtk_version}/{key}"] = backup

        for qt_version in ("qt5ct", "qt6ct"):
            path = _safe_path(config_home / qt_version / f"{qt_version}.conf", home)
            existing = path.read_bytes() if path.is_file() else None
            payload = _merge_ini_setting(existing, "Appearance", "icon_theme", ICON_THEME)
            backup = _atomic_write(path, payload, home)
            changed_files.append((path, backup))
            if backup is not None:
                backups[f"{qt_version}.conf"] = backup

        crest_dir = _safe_path(data_home / "ouroboros", home)
        crest_dir.mkdir(parents=True, exist_ok=True, mode=0o755)
        crest_path = _safe_path(crest_dir / "crest.svg", home)
        crest_backup = _atomic_write(crest_path, _source_bytes(root, "brand/crest.svg"), home)
        changed_files.append((crest_path, crest_backup))
        if crest_backup is not None:
            backups["crest.svg"] = crest_backup

        flatpak_access = _grant_flatpak_theme_access(icons_root, legacy_icons_root, runner)
        _configure_gsettings(runner)
        print(f"Installed icon theme: {icons_root / ICON_THEME}")
        print(f"Installed Hyprcursor and XCursor theme: {icons_root / CURSOR_THEME}")
        print(f"Mirrored the same two themes for legacy clients: {legacy_icons_root}")
        print("Configured GTK 3/4 and Qt 5/6 icon preferences.")
        print(f"Installed the master heraldic crest: {crest_path}")
        print("Flatpak themes are exposed read-only." if flatpak_access else "Flatpak was unavailable; no sandbox override was needed.")
        for name, backup in backups.items():
            print(f"Preserved previous {name}: {backup}")
        return {"icons": icons_root / ICON_THEME, "cursor": icons_root / CURSOR_THEME}
    except Exception:
        # Restore changed user config files and both previous theme directories.
        for path, backup in reversed(changed_files):
            try:
                if backup is not None and backup.exists():
                    os.replace(backup, path)
                elif path.exists() and path.is_file():
                    path.unlink()
            except OSError:
                pass
        for target, backup in reversed(installed_trees):
            try:
                if target.exists() and target.is_dir() and not target.is_symlink():
                    shutil.rmtree(target)
                if backup is not None and backup.exists():
                    os.replace(backup, target)
            except OSError:
                pass
        for stage, _target in staged:
            if stage.exists():
                shutil.rmtree(stage, ignore_errors=True)
        raise


def main() -> int:
    args = sys.argv[1:]
    if args not in ([], ["--dry-run"]):
        print("Usage: deploy-brand-assets.py [--dry-run]", file=sys.stderr)
        return 2
    try:
        if os.geteuid() == 0:
            raise DeploymentError("Run theme deployment as the normal desktop user.")
        root = Path(__file__).resolve().parents[2]
        for relative in SOURCE_FILES:
            _source_bytes(root, relative)
        _load_cursor_pngs(root)
        home = _home()
        data_value = os.environ.get("XDG_DATA_HOME")
        data_home = Path(data_value) if data_value else home / ".local" / "share"
        if not data_home.is_absolute():
            raise DeploymentError("XDG_DATA_HOME must be an absolute path.")
        icons_root = _safe_path(data_home / "icons", home)
        if "--dry-run" in args:
            print("PLAN ONLY — install one Ouroboros Arcana icon theme and one Ouroboros Cursor theme.")
            print(f"Icon destination: {icons_root / ICON_THEME}")
            print(f"Cursor destination: {icons_root / CURSOR_THEME}")
            print("GTK 3/4, Qt 5/6, Hyprcursor, XCursor and Flatpak integration will be configured.")
            print("No files, settings, services or application permissions were changed.")
            return 0
        deploy(root, home)
        return 0
    except (OSError, DeploymentError, UnicodeError) as exc:
        print(f"Ouroboros brand asset deployment failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
