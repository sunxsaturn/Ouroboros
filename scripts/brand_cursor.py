#!/usr/bin/env python3
"""Build and safely recolor Ouroboros's Hyprcursor and XCursor cursor themes."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from typing import Callable, Sequence

import brand_palette

CURSOR_THEME = "Ouroboros-Cursor"
CURSOR_SIZE = 30
SDDM_SNAPSHOT_DIR = Path("/var/lib/sddm/ouroboros")
DEFAULT_POINTER_STYLE = "broadsword"
POINTER_STYLE_OPTIONS = {
    "broadsword": "Royal broadsword",
}
POINTER_STYLE_SOURCES = {
    "broadsword": "pointer_broadsword",
}
POINTER_STYLE_HOTSPOTS = {
    "broadsword": (4, 4),
}
LEGACY_POINTER_STYLES = frozenset({
    "dragon-talon", "scepter", "quill", "grimoire",
})
CURSOR_SOURCES = (
    "pointer", "pointer_broadsword", "pointer_scepter", "pointer_quill", "pointer_grimoire",
    "selection_sword", "text", "busy", "crosshair", "move",
    "grab", "grabbed", "resize_ew", "resize_ns", "resize_diag", "resize_anti", "forbidden",
)
# XCursor shape name -> (source image, hotspot x, hotspot y).
XCURSOR_MAP = {
    "left_ptr": ("pointer", 5, 3), "default": ("pointer", 5, 3), "arrow": ("pointer", 5, 3),
    "hand2": ("pointer", 5, 3), "pointer": ("pointer", 5, 3), "pointing_hand": ("pointer", 5, 3),
    "text": ("text", 31, 31), "xterm": ("text", 31, 31), "ibeam": ("text", 31, 31),
    "wait": ("busy", 32, 32), "watch": ("busy", 32, 32), "progress": ("busy", 32, 32),
    "crosshair": ("crosshair", 32, 32),
    "move": ("move", 32, 32), "fleur": ("move", 32, 32), "size_all": ("move", 32, 32),
    "grab": ("grab", 32, 7), "openhand": ("grab", 32, 7),
    "grabbing": ("grabbed", 32, 8), "closedhand": ("grabbed", 32, 8),
    "ew-resize": ("resize_ew", 32, 32), "size_hor": ("resize_ew", 32, 32), "col-resize": ("resize_ew", 32, 32),
    "ns-resize": ("resize_ns", 32, 32), "size_ver": ("resize_ns", 32, 32), "row-resize": ("resize_ns", 32, 32),
    "nwse-resize": ("resize_diag", 32, 32), "nesw-resize": ("resize_anti", 32, 32),
    "size_fdiag": ("resize_diag", 32, 32), "size_bdiag": ("resize_anti", 32, 32),
    "not-allowed": ("forbidden", 32, 32), "no-drop": ("forbidden", 32, 32),
    "right_ptr": ("pointer", 5, 3), "top_left_arrow": ("pointer", 5, 3),
    "left_ptr_watch": ("busy", 7, 4),
    "hand1": ("pointer", 5, 3), "help": ("pointer", 5, 3), "context-menu": ("pointer", 5, 3),
    "copy": ("pointer", 5, 3), "alias": ("pointer", 5, 3), "dnd-copy": ("pointer", 5, 3),
    "dnd-link": ("pointer", 5, 3), "dnd-ask": ("pointer", 5, 3),
    "dnd-move": ("move", 32, 32), "all-scroll": ("move", 32, 32),
    "cross": ("crosshair", 32, 32), "cell": ("crosshair", 32, 32),
    "circle": ("crosshair", 32, 32), "target": ("crosshair", 32, 32),
    "vertical-text": ("text", 31, 31), "zoom-in": ("crosshair", 32, 32),
    "zoom-out": ("crosshair", 32, 32),
    "n-resize": ("resize_ns", 32, 32), "s-resize": ("resize_ns", 32, 32),
    "top_side": ("resize_ns", 32, 32), "bottom_side": ("resize_ns", 32, 32),
    "e-resize": ("resize_ew", 32, 32), "w-resize": ("resize_ew", 32, 32),
    "left_side": ("resize_ew", 32, 32), "right_side": ("resize_ew", 32, 32),
    "ne-resize": ("resize_anti", 32, 32), "sw-resize": ("resize_anti", 32, 32),
    "top_right_corner": ("resize_anti", 32, 32), "bottom_left_corner": ("resize_anti", 32, 32),
    "nw-resize": ("resize_diag", 32, 32), "se-resize": ("resize_diag", 32, 32),
    "top_left_corner": ("resize_diag", 32, 32), "bottom_right_corner": ("resize_diag", 32, 32),
}
# Hyprcursor shape directory -> (source, overridden names, normalized hotspot).
HYPRCURSOR_MAP = {
    "left_ptr": ("pointer", ("default", "arrow", "left_ptr", "right_ptr", "top_left_arrow"), (0.0781, 0.0469)),
    "hand": ("pointer", ("pointer", "hand2", "hand1", "pointing_hand", "help", "context-menu", "copy", "alias", "dnd-copy", "dnd-link", "dnd-ask"), (0.0781, 0.0469)),
    "text": ("text", ("text", "xterm", "ibeam", "vertical-text"), (0.5, 0.5)),
    "wait": ("busy", ("wait", "watch", "left_ptr_watch"), (0.5, 0.5)),
    "progress": ("busy", ("progress",), (0.5, 0.5)),
    "crosshair": ("crosshair", ("crosshair", "cross", "cell", "circle", "target", "zoom-in", "zoom-out"), (0.5, 0.5)),
    "move": ("move", ("move", "fleur", "size_all", "all-scroll", "dnd-move"), (0.5, 0.5)),
    "grab": ("grab", ("grab", "openhand"), (0.5000, 0.1094)),
    "grabbing": ("grabbed", ("grabbing", "closedhand"), (0.5000, 0.1250)),
    "ew-resize": ("resize_ew", ("ew-resize", "size_hor", "col-resize", "e-resize", "w-resize", "left_side", "right_side"), (0.5, 0.5)),
    "ns-resize": ("resize_ns", ("ns-resize", "size_ver", "row-resize", "n-resize", "s-resize", "top_side", "bottom_side"), (0.5, 0.5)),
    "nwse-resize": ("resize_diag", ("nwse-resize", "size_fdiag", "nw-resize", "se-resize", "top_left_corner", "bottom_right_corner"), (0.5, 0.5)),
    "nesw-resize": ("resize_anti", ("nesw-resize", "size_bdiag", "ne-resize", "sw-resize", "top_right_corner", "bottom_left_corner"), (0.5, 0.5)),
    "not-allowed": ("forbidden", ("not-allowed", "no-drop"), (0.5, 0.5)),
}

Runner = Callable[..., subprocess.CompletedProcess[str]]


class CursorPaletteError(RuntimeError):
    """A cursor theme could not be validated or recolored safely."""


def _safe_user_path(path: Path, home: Path) -> Path:
    absolute = Path(os.path.abspath(os.fspath(path)))
    if absolute == home or home not in absolute.parents:
        raise CursorPaletteError("A cursor theme path resolves outside the user's home.")
    current = home
    for part in absolute.relative_to(home).parts:
        current = current / part
        if current.is_symlink():
            raise CursorPaletteError(f"Refusing a symlink in the cursor theme path: {current}")
    resolved = absolute.resolve(strict=False)
    if resolved == home or home not in resolved.parents:
        raise CursorPaletteError("A cursor theme path resolves outside the user's home.")
    return absolute


def _read_regular(path: Path, *, maximum: int = 1024 * 1024) -> bytes:
    try:
        info = path.lstat()
    except OSError as exc:
        raise CursorPaletteError(f"Cursor source is unavailable: {path.name}") from exc
    if not path.is_file() or path.is_symlink() or info.st_size <= 0 or info.st_size > maximum:
        raise CursorPaletteError(f"Cursor source is not a bounded regular file: {path.name}")
    try:
        data = path.read_bytes()
        data.decode("utf-8")
    except (OSError, UnicodeError) as exc:
        raise CursorPaletteError(f"Cursor source is not valid UTF-8: {path.name}") from exc
    if b"\0" in data:
        raise CursorPaletteError(f"Cursor source contains binary data: {path.name}")
    return data


def _run(argv: Sequence[str], *, runner: Runner, timeout: float = 12.0, env: dict[str, str] | None = None) -> str:
    try:
        result = runner(
            list(argv), stdin=subprocess.DEVNULL, capture_output=True, text=True,
            timeout=timeout, check=False, shell=False, env=env,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CursorPaletteError(f"Could not run {argv[0]}: {exc}") from exc
    if result.returncode != 0:
        detail = " ".join((result.stderr or result.stdout or "command failed").split())[:240]
        raise CursorPaletteError(f"{Path(argv[0]).name} failed: {detail}")
    return result.stdout or ""


def _cursor_style_path(home: Path) -> Path:
    configured = os.environ.get("XDG_CONFIG_HOME")
    config_home = Path(configured) if configured else home / ".config"
    if not config_home.is_absolute():
        raise CursorPaletteError("XDG_CONFIG_HOME must be an absolute path.")
    return _safe_user_path(config_home / "ouroboros" / "cursor-style.json", home)


def load_pointer_style(home: Path | None = None) -> str:
    """Read the user's selected pointer silhouette, defaulting safely on first use."""
    try:
        current_home = (Path(home) if home is not None else Path.home()).resolve(strict=True)
    except OSError as exc:
        raise CursorPaletteError("The desktop user's home directory is unavailable.") from exc
    path = _cursor_style_path(current_home)
    if not path.exists():
        return DEFAULT_POINTER_STYLE
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 4096:
        raise CursorPaletteError("The saved pointer style preference is unsafe or oversized.")
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise CursorPaletteError("The saved pointer style preference is invalid.") from exc
    if not isinstance(state, dict) or state.get("schema") != 1 or state.get("pointer_style") not in (*POINTER_STYLE_SOURCES, *LEGACY_POINTER_STYLES):
        raise CursorPaletteError("The saved pointer style preference has an unsupported schema or value.")
    selected = str(state["pointer_style"])
    if selected != DEFAULT_POINTER_STYLE:
        # Earlier builds exposed several pointer variants. The desktop now has
        # one canonical pointer family; migrate saved choices without leaving
        # a stale preference that can reappear after the next wallpaper change.
        payload = (json.dumps(
            {"schema": 1, "pointer_style": DEFAULT_POINTER_STYLE},
            sort_keys=True,
        ) + "\n").encode("utf-8")
        _atomic_user_write(path, payload)
        return DEFAULT_POINTER_STYLE
    return selected


def _atomic_user_write(path: Path, payload: bytes, *, mode: int = 0o600) -> None:
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise CursorPaletteError(f"Refusing to replace an unsafe pointer preference: {path.name}")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode & 0o777)
        os.replace(temporary, path)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def set_pointer_style(style: str, home: Path | None = None, *, runner: Runner = subprocess.run) -> str:
    """Persist a pointer silhouette and rebuild both cursor formats transactionally."""
    if style not in POINTER_STYLE_SOURCES:
        raise CursorPaletteError("Choose a supported Ouroboros pointer style.")
    try:
        current_home = (Path(home) if home is not None else Path.home()).resolve(strict=True)
    except OSError as exc:
        raise CursorPaletteError("The desktop user's home directory is unavailable.") from exc
    path = _cursor_style_path(current_home)
    previous: bytes | None = None
    previous_mode = 0o600
    if path.exists():
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 4096:
            raise CursorPaletteError("The saved pointer style preference is unsafe or oversized.")
        previous = path.read_bytes()
        previous_mode = path.stat().st_mode & 0o777
    payload = (json.dumps({"schema": 1, "pointer_style": style}, sort_keys=True) + "\n").encode("utf-8")
    _atomic_user_write(path, payload)
    try:
        try:
            from wallpaper import engine as wallpaper_engine
            palette = wallpaper_engine.load_palette(current_home)
        except ImportError:
            palette = None
        if palette is None:
            palette = {"schema": 1, "accent": "#b51e3a", "fallback_used": False}
        apply_wallpaper_palette(palette, home=current_home, runner=runner)
    except Exception:
        try:
            if previous is None:
                path.unlink(missing_ok=True)
            else:
                _atomic_user_write(path, previous, mode=previous_mode)
        except OSError:
            pass
        raise
    return style


def _palette_signature(palette: object, pointer_style: str = DEFAULT_POINTER_STYLE) -> dict[str, object]:
    hue, saturation, _value = brand_palette._palette_target(palette)
    if pointer_style not in POINTER_STYLE_SOURCES:
        raise CursorPaletteError("Choose a supported Ouroboros pointer style.")
    return {"schema": 1, "hue": round(hue, 8), "saturation": round(saturation, 8), "pointer_style": pointer_style}


def _write_palette_signature(
    stage: Path,
    signature: dict[str, object],
    *,
    manager_refreshed: bool = False,
) -> None:
    path = stage / "templates" / "palette-state.json"
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
    payload = dict(signature)
    payload["manager_refreshed"] = manager_refreshed
    data = (json.dumps(payload, sort_keys=True) + "\n").encode("utf-8")
    descriptor, temporary = tempfile.mkstemp(prefix=".palette-state.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def build_cursor_theme(
    source_root: Path,
    stage: Path,
    palette: object,
    *,
    pointer_style: str = DEFAULT_POINTER_STYLE,
    index_data: bytes | None = None,
    manifest_data: bytes | None = None,
    runner: Runner = subprocess.run,
) -> None:
    """Build both cursor formats from immutable SVG sources in source_root/source."""
    if pointer_style not in POINTER_STYLE_SOURCES:
        raise CursorPaletteError("Choose a supported Ouroboros pointer style.")
    source_dir = source_root / "source"
    if source_dir.is_symlink() or not source_dir.is_dir():
        raise CursorPaletteError("Immutable cursor SVG source directory is missing or unsafe.")
    if index_data is None:
        index_data = _read_regular(source_root / "index.theme")
    if manifest_data is None:
        manifest_data = _read_regular(source_root / "manifest.hl")
    if not isinstance(index_data, bytes) or not index_data or not isinstance(manifest_data, bytes) or not manifest_data:
        raise CursorPaletteError("Cursor theme metadata is missing.")
    try:
        index_data.decode("utf-8")
        manifest_data.decode("utf-8")
    except UnicodeError as exc:
        raise CursorPaletteError("Cursor theme metadata is not valid UTF-8.") from exc

    cursor_output = stage / "cursors"
    hypr_output = stage / "hyprcursors"
    for target in (cursor_output, hypr_output):
        if target.is_symlink():
            raise CursorPaletteError(f"Refusing a symlinked cursor output: {target.name}")
        if target.exists():
            if not target.is_dir():
                raise CursorPaletteError(f"Cursor output is not a directory: {target.name}")
            shutil.rmtree(target)
        target.mkdir(parents=True, mode=0o755)

    (stage / "index.theme").write_bytes(index_data)
    (stage / "manifest.hl").write_bytes(manifest_data)
    templates = stage / "templates" / "source"
    templates.mkdir(parents=True, exist_ok=True, mode=0o755)

    source_images: dict[str, bytes] = {}
    for name in CURSOR_SOURCES:
        raw = _read_regular(source_dir / f"{name}.svg")
        (templates / f"{name}.svg").write_bytes(raw)
        source_images[name] = brand_palette.recolor_svg(raw, palette)

    with tempfile.TemporaryDirectory(prefix="ouroboros-cursor-build-") as temporary:
        temp = Path(temporary)
        png_paths: dict[tuple[str, int], Path] = {}
        for name, data in source_images.items():
            svg_path = temp / f"{name}.svg"
            svg_path.write_bytes(data)
            for size in (CURSOR_SIZE, CURSOR_SIZE * 2):
                png_path = temp / f"{name}-{size}.png"
                _run(
                    ["rsvg-convert", f"--width={size}", f"--height={size}",
                     f"--output={png_path}", str(svg_path)],
                    runner=runner,
                )
                if not png_path.is_file() or png_path.stat().st_size <= 0:
                    raise CursorPaletteError(f"Could not render the {name} cursor at {size}px.")
                png_paths[(name, size)] = png_path

        # Many XCursor aliases share both artwork and hotspot. Render each unique
        # combination once, then hard-link the immutable binary for its aliases.
        binaries: dict[tuple[str, int, int], Path] = {}
        pointer_source = POINTER_STYLE_SOURCES[pointer_style]
        pointer_hotspot_x, pointer_hotspot_y = POINTER_STYLE_HOTSPOTS[pointer_style]
        for cursor_name, (source_name, hotspot_x, hotspot_y) in XCURSOR_MAP.items():
            if source_name == "pointer":
                source_name = pointer_source
                hotspot_x, hotspot_y = pointer_hotspot_x, pointer_hotspot_y
            key = (source_name, hotspot_x, hotspot_y)
            target = cursor_output / cursor_name
            cached = binaries.get(key)
            if cached is None:
                config = temp / f"{len(binaries)}.conf"
                entries = []
                for size in (CURSOR_SIZE, CURSOR_SIZE * 2):
                    xhot = round(hotspot_x * size / 64)
                    yhot = round(hotspot_y * size / 64)
                    if not (0 <= xhot < size and 0 <= yhot < size):
                        raise CursorPaletteError(f"The {cursor_name} cursor hotspot is outside its image.")
                    entries.append(f"{size} {xhot} {yhot} {png_paths[(source_name, size)]}")
                config.write_text("\n".join(entries) + "\n", encoding="utf-8")
                cached = temp / f"xcursor-{len(binaries)}"
                _run(["xcursorgen", str(config), str(cached)], runner=runner)
                if not cached.is_file() or cached.stat().st_size <= 0:
                    raise CursorPaletteError(f"Could not generate the {cursor_name} XCursor.")
                binaries[key] = cached
            try:
                os.link(cached, target)
            except OSError:
                shutil.copy2(cached, target)

    pointer_hotspot = POINTER_STYLE_HOTSPOTS[pointer_style]
    pointer_source = POINTER_STYLE_SOURCES[pointer_style]
    for cursor_name, (source_name, aliases, hotspot) in HYPRCURSOR_MAP.items():
        if source_name == "pointer":
            source_name = pointer_source
            hotspot = (pointer_hotspot[0] / 64, pointer_hotspot[1] / 64)
        directory = hypr_output / cursor_name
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

    _write_palette_signature(stage, _palette_signature(palette, pointer_style))


def _theme_roots(home: Path) -> tuple[Path, ...]:
    configured = os.environ.get("XDG_DATA_HOME")
    data_home = Path(configured) if configured else home / ".local" / "share"
    if not data_home.is_absolute():
        raise CursorPaletteError("XDG_DATA_HOME must be absolute.")
    return tuple(dict.fromkeys((
        _safe_user_path(data_home / "icons" / CURSOR_THEME, home),
        _safe_user_path(home / ".icons" / CURSOR_THEME, home),
    )))


def _palette_state(theme: Path) -> dict[str, object] | None:
    path = theme / "templates" / "palette-state.json"
    if path.is_symlink() or not path.is_file():
        return None
    try:
        if path.stat().st_size > 4096:
            return None
        current = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    return current if isinstance(current, dict) else None


def _signature_matches(theme: Path, expected: dict[str, object]) -> bool:
    current = _palette_state(theme)
    return current is not None and all(current.get(key) == value for key, value in expected.items())


def _set_manager_refreshed(theme: Path, refreshed: bool, home: Path) -> None:
    state = _palette_state(theme)
    if state is None:
        raise CursorPaletteError("The cursor palette state is unavailable.")
    state["manager_refreshed"] = refreshed
    path = _safe_user_path(theme / "templates" / "palette-state.json", home)
    data = (json.dumps(state, sort_keys=True) + "\n").encode("utf-8")
    descriptor, temporary = tempfile.mkstemp(prefix=".palette-state.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def _active_hyprland_signature() -> str | None:
    """Resolve a live, user-owned Hyprland control socket, including from systemd."""
    runtime_value = os.environ.get("XDG_RUNTIME_DIR", "")
    if not runtime_value:
        return None
    runtime = Path(runtime_value)
    if not runtime.is_absolute() or runtime.is_symlink() or not runtime.is_dir():
        return None
    try:
        runtime_info = runtime.lstat()
        if runtime_info.st_uid != os.getuid() or not stat.S_ISDIR(runtime_info.st_mode):
            return None
        instances_root = runtime / "hypr"
        if instances_root.is_symlink():
            return None
        root_info = instances_root.lstat()
        if (
            not stat.S_ISDIR(root_info.st_mode)
            or root_info.st_uid != os.getuid()
        ):
            return None

        requested = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", "").strip()
        available = sorted(item.name for item in instances_root.iterdir())
        names = (
            [requested, *(name for name in available if name != requested)]
            if requested and re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", requested)
            else available
        )
        live: list[str] = []
        for name in names:
            if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", name):
                continue
            instance = instances_root / name
            try:
                instance_info = instance.lstat()
                socket_path = instance / ".socket.sock"
                socket_info = socket_path.lstat()
            except OSError:
                continue
            if (
                not stat.S_ISDIR(instance_info.st_mode)
                or instance_info.st_uid != os.getuid()
                or not stat.S_ISSOCK(socket_info.st_mode)
                or socket_info.st_uid != os.getuid()
            ):
                continue
            # Do not trust stale variables or orphaned socket inodes.
            probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                probe.settimeout(0.25)
                probe.connect(str(socket_path))
            except OSError:
                continue
            finally:
                probe.close()
            live.append(name)
        if requested in live:
            return requested
        return live[0] if len(live) == 1 else None
    except OSError:
        return None


def _has_live_cursor_manager() -> bool:
    return bool(
        _active_hyprland_signature()
        and shutil.which("hyprctl", path="/usr/bin:/bin")
    )


def _refresh_cursor_manager(runner: Runner) -> bool:
    """Refresh only Hyprland's cursor manager; never reload the compositor config."""
    signature = _active_hyprland_signature()
    executable = shutil.which("hyprctl", path="/usr/bin:/bin")
    if not signature or not executable:
        return False
    environment = {
        "PATH": "/usr/bin:/bin",
        **{key: os.environ[key] for key in (
            "HOME", "XDG_RUNTIME_DIR", "WAYLAND_DISPLAY"
        ) if key in os.environ},
        "HYPRLAND_INSTANCE_SIGNATURE": signature,
    }
    _run(
        [executable, "setcursor", CURSOR_THEME, str(CURSOR_SIZE)],
        runner=runner,
        timeout=5.0,
        env=environment,
    )
    return True


def sync_sddm_xcursor(theme: Path) -> bool:
    """Mirror XCursor assets into SDDM's restricted snapshot for the next greeter."""
    snapshot = SDDM_SNAPSHOT_DIR
    if not snapshot.exists() and not snapshot.is_symlink():
        return False
    try:
        directory_info = snapshot.lstat()
        if not stat.S_ISDIR(directory_info.st_mode) or stat.S_ISLNK(directory_info.st_mode) or directory_info.st_uid != 0 or directory_info.st_mode & 0o002:
            raise CursorPaletteError("SDDM cursor snapshot directory is not safely root-owned.")
        if theme.is_symlink() or not theme.is_dir():
            raise CursorPaletteError("The active Ouroboros cursor theme is missing or unsafe.")
        index_data = _read_regular(theme / "index.theme")
        source_cursors = theme / "cursors"
        if source_cursors.is_symlink() or not source_cursors.is_dir():
            raise CursorPaletteError("The active XCursor payload is missing or unsafe.")
        icons_root = snapshot / "icons"
        if icons_root.exists() or icons_root.is_symlink():
            info = icons_root.lstat()
            if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode) or info.st_mode & 0o022 or info.st_uid not in {0, os.getuid()}:
                raise CursorPaletteError("The SDDM cursor icon directory is unsafe.")
        else:
            icons_root.mkdir(mode=0o755)
        os.chmod(icons_root, 0o755)
        target = icons_root / CURSOR_THEME
        stage = Path(tempfile.mkdtemp(prefix=f".{CURSOR_THEME}.stage-", dir=icons_root))
        backup = None
        try:
            out = stage / "cursors"
            out.mkdir(mode=0o755)
            (stage / "index.theme").write_bytes(index_data)
            os.chmod(stage / "index.theme", 0o644)
            for item in sorted(source_cursors.rglob("*")):
                info = item.lstat()
                if stat.S_ISLNK(info.st_mode):
                    raise CursorPaletteError(f"Refusing a symlink in the SDDM cursor payload: {item.name}")
                relative = item.relative_to(source_cursors)
                destination = out / relative
                if stat.S_ISDIR(info.st_mode):
                    destination.mkdir(parents=True, exist_ok=True, mode=0o755)
                elif stat.S_ISREG(info.st_mode) and 0 < info.st_size <= 4 * 1024 * 1024:
                    destination.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
                    shutil.copyfile(item, destination)
                    os.chmod(destination, 0o644)
                else:
                    raise CursorPaletteError(f"Refusing an unsupported SDDM cursor asset: {item.name}")
            for directory in (stage, out, *(item for item in out.rglob("*") if item.is_dir())):
                os.chmod(directory, 0o755)
            if target.exists() or target.is_symlink():
                info = target.lstat()
                if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode) or info.st_mode & 0o022 or info.st_uid != os.getuid():
                    raise CursorPaletteError("The previous SDDM cursor theme is not owned safely by the desktop user.")
                backup = icons_root / f".{CURSOR_THEME}.previous"
                if backup.exists() or backup.is_symlink():
                    if backup.is_symlink() or not backup.is_dir():
                        raise CursorPaletteError("The SDDM cursor recovery path is unsafe.")
                    shutil.rmtree(backup)
                os.replace(target, backup)
            try:
                os.replace(stage, target)
            except OSError:
                if backup is not None and backup.exists() and not target.exists():
                    os.replace(backup, target)
                raise
            if backup is not None and backup.exists():
                shutil.rmtree(backup)
            return True
        finally:
            if stage.exists() and stage.is_dir() and not stage.is_symlink():
                shutil.rmtree(stage, ignore_errors=True)
    except (OSError, CursorPaletteError) as exc:
        if isinstance(exc, CursorPaletteError):
            raise
        raise CursorPaletteError(f"Could not publish the SDDM cursor: {exc}") from exc


def apply_wallpaper_palette(
    palette: object,
    home: Path | None = None,
    *,
    runner: Runner = subprocess.run,
) -> bool:
    """Publish wallpaper hue to both cursor formats and retry incomplete live refreshes."""
    try:
        current_home = (Path(home) if home is not None else Path.home()).resolve(strict=True)
    except OSError as exc:
        raise CursorPaletteError("The desktop user's home directory is unavailable.") from exc
    pointer_style = load_pointer_style(current_home)
    signature = _palette_signature(palette, pointer_style)
    prepared: list[tuple[Path, Path]] = []
    replacements: list[tuple[Path, Path | None]] = []
    matched: list[Path] = []
    changed = False
    try:
        for theme in _theme_roots(current_home):
            if not theme.exists():
                continue
            if theme.is_symlink() or not theme.is_dir():
                raise CursorPaletteError(f"Refusing an unsafe cursor theme directory: {theme}")
            if _signature_matches(theme, signature):
                matched.append(theme)
                continue
            # Refuse links and special files anywhere in a theme before copying.
            for existing in theme.rglob("*"):
                _safe_user_path(existing, current_home)
                info = existing.lstat()
                if not (
                    (existing.is_dir() and not existing.is_symlink())
                    or (existing.is_file() and not existing.is_symlink())
                ):
                    raise CursorPaletteError(f"Refusing a special file in the cursor theme: {existing.name}")
            template_root = _safe_user_path(theme / "templates", current_home)
            source_root = template_root / "source"
            if not source_root.is_dir() or source_root.is_symlink():
                raise CursorPaletteError(
                    "The installed cursor theme has no immutable SVG sources; redeploy the latest Arcana assets first."
                )
            index_data = _read_regular(theme / "index.theme")
            manifest_data = _read_regular(theme / "manifest.hl")
            stage = Path(tempfile.mkdtemp(prefix=f".{CURSOR_THEME}.accent-", dir=theme.parent))
            prepared.append((stage, theme))
            shutil.rmtree(stage)
            shutil.copytree(theme, stage)
            build_cursor_theme(
                template_root,
                stage,
                palette,
                pointer_style=pointer_style,
                index_data=index_data,
                manifest_data=manifest_data,
                runner=runner,
            )

        for stage, theme in prepared:
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            backup = theme.with_name(f".{theme.name}.palette-backup.{stamp}")
            os.replace(theme, backup)
            try:
                os.replace(stage, theme)
            except OSError:
                os.replace(backup, theme)
                raise
            replacements.append((theme, backup))
            changed = True

        themes = [*matched, *(theme for _stage, theme in prepared)]
        # During boot there may be no live compositor. A false marker persists
        # and causes the first later wallpaper update to retry the narrow refresh.
        if _has_live_cursor_manager():
            # A wallpaper service can run with a stale systemd environment. We
            # resolve the actual Hyprland socket and refresh on every palette
            # publication, even when the hue signature did not change.
            try:
                refreshed = _refresh_cursor_manager(runner)
            except CursorPaletteError as exc:
                raise CursorPaletteError(
                    f"Cursor assets are staged, but Hyprland could not refresh them: {exc}"
                ) from exc
            if not refreshed:
                raise CursorPaletteError("Hyprland cursor-manager refresh was unavailable.")
            for theme in themes:
                _set_manager_refreshed(theme, True, current_home)

        # SDDM is outside the Wayland session. Publish the completed XCursor
        # assets for its next start; a snapshot error never rolls back the live
        # desktop cursor which Hyprland has already confirmed.
        if themes:
            try:
                sync_sddm_xcursor(themes[0])
            except CursorPaletteError as exc:
                print(f"Ouroboros: SDDM cursor snapshot update deferred: {exc}", file=sys.stderr)

        # Backups are kept until the running cursor manager confirms the new set.
        for _theme, backup in replacements:
            if backup is not None:
                try:
                    shutil.rmtree(backup)
                except OSError as exc:
                    print(
                        f"Ouroboros: an obsolete cursor-theme backup could not be removed: {backup} ({exc})",
                        file=sys.stderr,
                    )
        return changed
    except Exception:
        for theme, backup in reversed(replacements):
            try:
                if theme.exists() and theme.is_dir() and not theme.is_symlink():
                    shutil.rmtree(theme)
                if backup is not None and backup.exists():
                    os.replace(backup, theme)
            except OSError:
                pass
        raise
    finally:
        for stage, _theme in prepared:
            if stage.exists() and stage.is_dir() and not stage.is_symlink():
                shutil.rmtree(stage, ignore_errors=True)

