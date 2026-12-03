"""Validated, editable Hyprland keybindings with atomic reload and rollback."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import os
import re
import shutil
import stat
import subprocess
import tempfile


PROTECTED = Path("/mnt/storage")
START_MARKER = "-- >>> Ouroboros managed keybindings >>>"
END_MARKER = "-- <<< Ouroboros managed keybindings <<<"
MAX_CONFIG_BYTES = 256_000
MODIFIERS = {"SUPER", "ALT", "CTRL", "SHIFT"}
KEY_PATTERN = re.compile(r"(?:[A-Z]|[0-9]|Print|left|right|up|down|Return|Escape|space|Tab|F(?:[1-9]|1[0-2])|mouse:[0-9]{1,3})\Z")
LEGACY_START = "-- Core application shortcuts."
LEGACY_END = "-- Start the panel on every new Hyprland session."


class KeybindingError(ValueError):
    """Raised when a keybinding cannot be safely read or changed."""


@dataclass(frozen=True, slots=True)
class Keybinding:
    binding_id: str
    shortcut: str
    action: str
    category: str


@dataclass(frozen=True, slots=True)
class BindingSpec:
    binding_id: str
    shortcut: str
    action: str
    category: str
    lua_action: str
    mouse: bool = False


SPECS = (
    BindingSpec("terminal", "SUPER + Q", "Open terminal", "Applications", "hl.dsp.exec_cmd(terminal)"),
    BindingSpec("file-manager", "SUPER + E", "Open file manager", "Applications", "hl.dsp.exec_cmd(fileManager)"),
    BindingSpec("launcher", "SUPER + R", "Open application launcher", "Applications", "hl.dsp.exec_cmd(menu)"),
    BindingSpec("screenshot-monitor", "Print", "Capture active monitor", "Screenshots", 'hl.dsp.exec_cmd("hyprshot -m output -m active")'),
    BindingSpec("screenshot-window", "SUPER + Print", "Capture active window", "Screenshots", 'hl.dsp.exec_cmd("hyprshot -m window -m active")'),
    BindingSpec("screenshot-region", "SUPER + SHIFT + Print", "Select screenshot region", "Screenshots", 'hl.dsp.exec_cmd("hyprshot -m region")'),
    BindingSpec("close-window", "SUPER + C", "Close active window", "Window management", "hl.dsp.window.close()"),
    BindingSpec("toggle-floating", "SUPER + V", "Toggle floating window", "Window management", 'hl.dsp.window.float({ action = "toggle" })'),
    BindingSpec("focus-left", "SUPER + left", "Focus window left", "Focus navigation", 'hl.dsp.focus({ direction = "left" })'),
    BindingSpec("focus-right", "SUPER + right", "Focus window right", "Focus navigation", 'hl.dsp.focus({ direction = "right" })'),
    BindingSpec("focus-up", "SUPER + up", "Focus window up", "Focus navigation", 'hl.dsp.focus({ direction = "up" })'),
    BindingSpec("focus-down", "SUPER + down", "Focus window down", "Focus navigation", 'hl.dsp.focus({ direction = "down" })'),
    BindingSpec("move-window", "SUPER + mouse:272", "Move window within the workspace", "Window management", "hl.dsp.window.drag()", True),
    BindingSpec("resize-window", "SUPER + mouse:273", "Resize active window", "Window management", "hl.dsp.window.resize()", True),
    *tuple(
        BindingSpec(f"workspace-{number}", f"SUPER + {number % 10}", f"Switch to workspace {number}", "Workspaces",
                    f"hl.dsp.focus({{ workspace = {number} }})")
        for number in range(1, 11)
    ),
    *tuple(
        BindingSpec(f"workspace-move-{number}", f"SUPER + SHIFT + {number % 10}",
                    f"Move active window to workspace {number}", "Workspaces",
                    f"hl.dsp.window.move({{ workspace = {number} }})")
        for number in range(1, 11)
    ),
)
SPEC_BY_ID = {item.binding_id: item for item in SPECS}
if len(SPEC_BY_ID) != 34:
    raise RuntimeError("The built-in keybinding catalogue is incomplete.")


def _home_path(home: Path | None) -> Path:
    try:
        resolved = (home if home is not None else Path.home()).resolve(strict=True)
    except OSError as exc:
        raise KeybindingError("The user's home directory is unavailable.") from exc
    if resolved == PROTECTED or PROTECTED in resolved.parents:
        raise KeybindingError("The protected /mnt/storage path cannot be used.")
    return resolved


def _config_path(root: Path | None, home: Path | None) -> Path:
    if home is None and root is not None:
        return Path(root) / "config" / "hyprland" / "hyprland.lua"
    current_home = _home_path(home)
    config_value = os.environ.get("XDG_CONFIG_HOME")
    config_home = Path(config_value) if config_value else current_home / ".config"
    if not config_home.is_absolute():
        raise KeybindingError("XDG_CONFIG_HOME must be an absolute path.")
    absolute = Path(os.path.abspath(config_home))
    if absolute == PROTECTED or PROTECTED in absolute.parents:
        raise KeybindingError("The protected /mnt/storage path cannot be used.")
    if absolute == current_home or current_home not in absolute.parents:
        raise KeybindingError("Hyprland configuration must remain inside the user's home.")
    path = absolute / "hypr" / "hyprland.lua"
    current = current_home
    for component in (*absolute.relative_to(current_home).parts, "hypr", "hyprland.lua"):
        current = current / component
        if current.is_symlink():
            raise KeybindingError("Hyprland configuration paths cannot contain symlinks.")
    return path


def _read_source(path: Path) -> str:
    try:
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
            raise KeybindingError("The Hyprland configuration must be a regular, non-symlink file.")
        if info.st_size > MAX_CONFIG_BYTES:
            raise KeybindingError("The Hyprland configuration exceeds the safe size limit.")
        source = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise KeybindingError(f"Cannot read the Hyprland configuration: {exc}") from exc
    if "\x00" in source:
        raise KeybindingError("The Hyprland configuration contains a NUL byte.")
    return source


def _validate_shortcut(value: object, binding_id: str) -> str:
    if not isinstance(value, str) or not value or len(value) > 96 or any(c in value for c in "\r\n\x00"):
        raise KeybindingError("Enter a valid shortcut, such as SUPER + SHIFT + P.")
    parts = [part.strip() for part in value.split("+")]
    if len(parts) < 2 or len(parts) > 5 or any(not part for part in parts):
        raise KeybindingError("Use modifier + key format, such as SUPER + Q.")
    modifiers, key = parts[:-1], parts[-1]
    if len(set(modifiers)) != len(modifiers) or any(item not in MODIFIERS for item in modifiers):
        raise KeybindingError("Modifiers must be unique SUPER, ALT, CTRL or SHIFT values.")
    if not KEY_PATTERN.fullmatch(key):
        raise KeybindingError("That key is not supported. Use a letter, number, Print, arrow, function or mouse key.")
    if key.startswith("mouse:") and not modifiers:
        raise KeybindingError("Mouse gestures must include a modifier.")
    if binding_id in {"move-window", "resize-window"} and not key.startswith("mouse:"):
        raise KeybindingError("Window move and resize must remain mouse gestures.")
    if binding_id not in {"move-window", "resize-window"} and key.startswith("mouse:"):
        raise KeybindingError("Choose a keyboard key for this action.")
    return " + ".join([*modifiers, key])


def _managed_shortcuts(source: str) -> dict[str, str] | None:
    starts = [m.start() for m in re.finditer(re.escape(START_MARKER), source)]
    ends = [m.start() for m in re.finditer(re.escape(END_MARKER), source)]
    if not starts and not ends:
        return None
    if len(starts) != 1 or len(ends) != 1 or ends[0] < starts[0]:
        raise KeybindingError("The managed keybinding block is incomplete or duplicated.")
    block = source[starts[0]:ends[0] + len(END_MARKER)]
    found: dict[str, str] = {}
    for binding_id, shortcut in re.findall(
        r"^-- @ouroboros-binding ([a-z0-9-]+): (.+)$", block, re.MULTILINE
    ):
        if binding_id in found or binding_id not in SPEC_BY_ID:
            raise KeybindingError("The managed keybinding block contains an unknown or duplicated entry.")
        found[binding_id] = _validate_shortcut(shortcut, binding_id)
    if set(found) != set(SPEC_BY_ID):
        raise KeybindingError("The managed keybinding block does not contain all 34 supported controls.")
    if len(set(value.casefold() for value in found.values())) != len(found):
        raise KeybindingError("Two actions use the same shortcut.")
    if block != _render_block(found):
        raise KeybindingError("The managed keybinding declarations do not match their validated metadata.")
    return found


def _defaults(source: str) -> dict[str, str]:
    """Validate the tracked legacy declarations before offering editable defaults."""
    for marker in (LEGACY_START, LEGACY_END):
        if source.count(marker) != 1:
            raise KeybindingError("The tracked Hyprland profile does not contain one supported keybinding section.")
    if source.index(LEGACY_END) < source.index(LEGACY_START):
        raise KeybindingError("The tracked Hyprland keybinding section is malformed.")
    modifier_match = re.search(r'^local mainMod = "([A-Z]+)"$', source, re.MULTILINE)
    if not modifier_match or modifier_match.group(1) not in MODIFIERS:
        raise KeybindingError("The main modifier declaration is not recognized.")
    for variable in ("terminal", "fileManager", "menu"):
        if not re.search(rf'^local {variable} = "[A-Za-z0-9_.+-]+"$', source, re.MULTILINE):
            raise KeybindingError(f"The {variable} command declaration is not recognized.")
    required = (
        'hl.bind(mainMod .. " + Q", hl.dsp.exec_cmd(terminal))',
        'hl.bind(mainMod .. " + E", hl.dsp.exec_cmd(fileManager))',
        'hl.bind(mainMod .. " + R", hl.dsp.exec_cmd(menu))',
        'hl.bind("Print", hl.dsp.exec_cmd("hyprshot -m output -m active"))',
        'hl.bind(mainMod .. " + Print", hl.dsp.exec_cmd("hyprshot -m window -m active"))',
        'hl.bind(mainMod .. " + SHIFT + Print", hl.dsp.exec_cmd("hyprshot -m region"))',
        'hl.bind(mainMod .. " + C", hl.dsp.window.close())',
        'hl.bind(mainMod .. " + V", hl.dsp.window.float({ action = "toggle" }))',
        'hl.bind(mainMod .. " + mouse:272", hl.dsp.window.drag(), { mouse = true })',
        'hl.bind(mainMod .. " + mouse:273", hl.dsp.window.resize(), { mouse = true })',
    )
    if any(declaration not in source for declaration in required):
        raise KeybindingError("The tracked Hyprland profile has modified or missing binding declarations.")
    for direction in ("left", "right", "up", "down"):
        declaration = f'hl.bind(mainMod .. " + {direction}", hl.dsp.focus({{ direction = "{direction}" }}))'
        if declaration not in source:
            raise KeybindingError("The tracked Hyprland profile has modified focus bindings.")
    loop = "\n".join((
        "for i = 1, 10 do",
        "    local key = i % 10",
        '    hl.bind(mainMod .. " + " .. key, hl.dsp.focus({ workspace = i }))',
        '    hl.bind(mainMod .. " + SHIFT + " .. key, hl.dsp.window.move({ workspace = i }))',
        "end",
    ))
    if loop not in source:
        raise KeybindingError("The tracked Hyprland profile has a modified workspace binding loop.")
    modifier = modifier_match.group(1)
    return {
        item.binding_id: item.shortcut.replace("SUPER", modifier)
        for item in SPECS
    }


def _command_labels(source: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for variable in ("terminal", "fileManager", "menu"):
        match = re.search(rf'^local {variable} = "([A-Za-z0-9_.+-]+)"$', source, re.MULTILINE)
        if match is None:
            raise KeybindingError(f"The {variable} command declaration is not recognized.")
        values[variable] = match.group(1)
    return values


def _items(shortcuts: dict[str, str], source: str) -> tuple[Keybinding, ...]:
    commands = _command_labels(source)
    labels = {
        "terminal": f"Open terminal ({commands['terminal']})",
        "file-manager": f"Open file manager ({commands['fileManager']})",
        "launcher": f"Open application launcher ({commands['menu']})",
    }
    return tuple(
        Keybinding(item.binding_id, shortcuts[item.binding_id],
                   labels.get(item.binding_id, item.action), item.category)
        for item in SPECS
    )

def _render_block(shortcuts: dict[str, str]) -> str:
    lines = [
        START_MARKER,
        "-- Generated from validated Settings values. Edits are backed up and reloaded transactionally.",
    ]
    for item in SPECS:
        shortcut = shortcuts[item.binding_id]
        lines.append(f"-- @ouroboros-binding {item.binding_id}: {shortcut}")
        suffix = ", { mouse = true }" if item.mouse else ""
        lines.append(f'hl.bind("{shortcut}", {item.lua_action}{suffix})')
    lines.append(END_MARKER)
    return "\n".join(lines)


def _render_source(source: str, shortcuts: dict[str, str]) -> str:
    block = _render_block(shortcuts)
    managed = _managed_shortcuts(source)
    if managed is not None:
        start = source.index(START_MARKER)
        end = source.index(END_MARKER) + len(END_MARKER)
        return source[:start] + block + source[end:]
    start = source.index(LEGACY_START)
    end = source.index(LEGACY_END) + len(LEGACY_END)
    return source[:start] + block + source[end:]


def load_keybindings(
    root: Path | None = None,
    *,
    home: Path | None = None,
) -> tuple[Keybinding, ...]:
    """Read the live config when available; otherwise show the shipped defaults."""
    path = _config_path(root, home)
    if not path.exists() and root is not None and home is not None:
        # A fresh account may not yet have an active Hyprland config. Show the
        # tracked profile defaults without writing to the repository or $HOME.
        path = Path(root) / "config" / "hyprland" / "hyprland.lua"
    source = _read_source(path)
    shortcuts = _managed_shortcuts(source)
    if shortcuts is None:
        shortcuts = _defaults(source)
    return _items(shortcuts, source)


def _atomic_write(path: Path, payload: bytes, mode: int) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = path.with_name(f"{path.name}.backup.{stamp}")
    suffix = 0
    while backup.exists() or backup.is_symlink():
        suffix += 1
        backup = path.with_name(f"{path.name}.backup.{stamp}.{suffix}")
    original = path.read_bytes()
    shutil.copy2(path, backup)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temp_name, mode)
        os.replace(temp_name, path)
        dir_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except Exception:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        if path.is_file() and not path.is_symlink():
            path.write_bytes(original)
        raise
    return backup


def _reload_hyprland(runner=subprocess.run) -> None:
    executable = shutil.which("hyprctl", path="/usr/bin:/bin")
    if not executable:
        raise KeybindingError("hyprctl is unavailable; open Settings inside the active Hyprland session.")
    env = {
        key: os.environ[key]
        for key in ("HOME", "XDG_RUNTIME_DIR", "WAYLAND_DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE")
        if key in os.environ
    }
    env.update({"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"})
    try:
        result = runner(
            [executable, "reload"], stdin=subprocess.DEVNULL,
            capture_output=True, text=True, timeout=10, check=False,
            shell=False, env=env,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise KeybindingError("Hyprland did not complete the keybinding reload.") from exc
    if result.returncode != 0:
        detail = " ".join((result.stderr or result.stdout).split())[:240]
        raise KeybindingError(detail or "Hyprland rejected the updated keybindings.")


def apply_binding(
    binding_id: str,
    shortcut: str,
    root: Path | None = None,
    *,
    home: Path | None = None,
    runner=subprocess.run,
) -> str:
    """Change one supported action; save a backup, reload, and roll back on failure."""
    if binding_id not in SPEC_BY_ID:
        raise KeybindingError("That keybinding action is not editable.")
    path = _config_path(root, home)
    source = _read_source(path)
    shortcuts = _managed_shortcuts(source)
    if shortcuts is None:
        shortcuts = _defaults(source)
    shortcuts[binding_id] = _validate_shortcut(shortcut, binding_id)
    if len(set(value.casefold() for value in shortcuts.values())) != len(shortcuts):
        raise KeybindingError("That shortcut is already assigned to another action.")
    rendered = _render_source(source, shortcuts).encode("utf-8")
    mode = stat.S_IMODE(path.stat().st_mode)
    original = path.read_bytes()
    backup = _atomic_write(path, rendered, mode)
    try:
        _reload_hyprland(runner)
    except Exception as exc:
        fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.rollback.", dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(original)
                stream.flush()
                os.fsync(stream.fileno())
            os.chmod(temp_name, mode)
            os.replace(temp_name, path)
        finally:
            try:
                os.unlink(temp_name)
            except FileNotFoundError:
                pass
        try:
            _reload_hyprland(runner)
        except Exception:
            pass
        raise KeybindingError(f"Keybinding update was rolled back: {exc}") from exc
    return f"Saved and reloaded. Backup: {backup.name}"


def filter_keybindings(
    bindings: tuple[Keybinding, ...] | list[Keybinding],
    query: str,
) -> tuple[Keybinding, ...]:
    """Case-insensitive search across shortcut, action and category."""
    needle = query.casefold().strip()
    if not needle:
        return tuple(bindings)
    return tuple(
        item for item in bindings
        if needle in " ".join((item.shortcut, item.action, item.category)).casefold()
    )
, source, re.MULTILINE)
    if not modifier_match or modifier_match.group(1) not in MODIFIERS:
        raise KeybindingError("The main modifier declaration is not recognized.")
    for variable in ("terminal", "fileManager", "menu"):
        if not re.search(rf'^local {variable} = "[A-Za-z0-9_.+-]+"

def _render_block(shortcuts: dict[str, str]) -> str:
    lines = [
        START_MARKER,
        "-- Generated from validated Settings values. Edits are backed up and reloaded transactionally.",
    ]
    for item in SPECS:
        shortcut = shortcuts[item.binding_id]
        lines.append(f"-- @ouroboros-binding {item.binding_id}: {shortcut}")
        suffix = ", { mouse = true }" if item.mouse else ""
        lines.append(f'hl.bind("{shortcut}", {item.lua_action}{suffix})')
    lines.append(END_MARKER)
    return "\n".join(lines)


def _render_source(source: str, shortcuts: dict[str, str]) -> str:
    block = _render_block(shortcuts)
    managed = _managed_shortcuts(source)
    if managed is not None:
        start = source.index(START_MARKER)
        end = source.index(END_MARKER) + len(END_MARKER)
        return source[:start] + block + source[end:]
    start = source.index(LEGACY_START)
    end = source.index(LEGACY_END) + len(LEGACY_END)
    return source[:start] + block + source[end:]


def load_keybindings(
    root: Path | None = None,
    *,
    home: Path | None = None,
) -> tuple[Keybinding, ...]:
    """Read the live config when available; otherwise show the shipped defaults."""
    path = _config_path(root, home)
    if not path.exists():
        if root is None:
            raise KeybindingError("The active Hyprland configuration is not installed.")
        source = _read_source(path)
        shortcuts = _defaults(source)
    else:
        source = _read_source(path)
        shortcuts = _managed_shortcuts(source)
        if shortcuts is None:
            shortcuts = _defaults(source)
    return tuple(
        Keybinding(
            item.binding_id, shortcuts[item.binding_id], item.action, item.category
        )
        for item in SPECS
    )


def _atomic_write(path: Path, payload: bytes, mode: int) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = path.with_name(f"{path.name}.backup.{stamp}")
    suffix = 0
    while backup.exists() or backup.is_symlink():
        suffix += 1
        backup = path.with_name(f"{path.name}.backup.{stamp}.{suffix}")
    original = path.read_bytes()
    shutil.copy2(path, backup)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temp_name, mode)
        os.replace(temp_name, path)
        dir_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except Exception:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        if path.is_file() and not path.is_symlink():
            path.write_bytes(original)
        raise
    return backup


def _reload_hyprland(runner=subprocess.run) -> None:
    executable = shutil.which("hyprctl", path="/usr/bin:/bin")
    if not executable:
        raise KeybindingError("hyprctl is unavailable; open Settings inside the active Hyprland session.")
    env = {
        key: os.environ[key]
        for key in ("HOME", "XDG_RUNTIME_DIR", "WAYLAND_DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE")
        if key in os.environ
    }
    env.update({"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"})
    try:
        result = runner(
            [executable, "reload"], stdin=subprocess.DEVNULL,
            capture_output=True, text=True, timeout=10, check=False,
            shell=False, env=env,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise KeybindingError("Hyprland did not complete the keybinding reload.") from exc
    if result.returncode != 0:
        detail = " ".join((result.stderr or result.stdout).split())[:240]
        raise KeybindingError(detail or "Hyprland rejected the updated keybindings.")


def apply_binding(
    binding_id: str,
    shortcut: str,
    root: Path | None = None,
    *,
    home: Path | None = None,
    runner=subprocess.run,
) -> str:
    """Change one supported action; save a backup, reload, and roll back on failure."""
    if binding_id not in SPEC_BY_ID:
        raise KeybindingError("That keybinding action is not editable.")
    path = _config_path(root, home)
    source = _read_source(path)
    shortcuts = _managed_shortcuts(source)
    if shortcuts is None:
        shortcuts = _defaults(source)
    shortcuts[binding_id] = _validate_shortcut(shortcut, binding_id)
    if len(set(value.casefold() for value in shortcuts.values())) != len(shortcuts):
        raise KeybindingError("That shortcut is already assigned to another action.")
    rendered = _render_source(source, shortcuts).encode("utf-8")
    mode = stat.S_IMODE(path.stat().st_mode)
    original = path.read_bytes()
    backup = _atomic_write(path, rendered, mode)
    try:
        _reload_hyprland(runner)
    except Exception as exc:
        fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.rollback.", dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(original)
                stream.flush()
                os.fsync(stream.fileno())
            os.chmod(temp_name, mode)
            os.replace(temp_name, path)
        finally:
            try:
                os.unlink(temp_name)
            except FileNotFoundError:
                pass
        try:
            _reload_hyprland(runner)
        except Exception:
            pass
        raise KeybindingError(f"Keybinding update was rolled back: {exc}") from exc
    return f"Saved and reloaded. Backup: {backup.name}"


def filter_keybindings(
    bindings: tuple[Keybinding, ...] | list[Keybinding],
    query: str,
) -> tuple[Keybinding, ...]:
    """Case-insensitive search across shortcut, action and category."""
    needle = query.casefold().strip()
    if not needle:
        return tuple(bindings)
    return tuple(
        item for item in bindings
        if needle in " ".join((item.shortcut, item.action, item.category)).casefold()
    )
, source, re.MULTILINE):
            raise KeybindingError(f"The {variable} command declaration is not recognized.")
    modifier = modifier_match.group(1)
    return {
        item.binding_id: item.shortcut.replace("SUPER", modifier)
        for item in SPECS
    }


def _command_labels(source: str) -> dict[str, str]:
    values = {}
    for variable in ("terminal", "fileManager", "menu"):
        match = re.search(rf'^local {variable} = "([A-Za-z0-9_.+-]+)"

def _render_block(shortcuts: dict[str, str]) -> str:
    lines = [
        START_MARKER,
        "-- Generated from validated Settings values. Edits are backed up and reloaded transactionally.",
    ]
    for item in SPECS:
        shortcut = shortcuts[item.binding_id]
        lines.append(f"-- @ouroboros-binding {item.binding_id}: {shortcut}")
        suffix = ", { mouse = true }" if item.mouse else ""
        lines.append(f'hl.bind("{shortcut}", {item.lua_action}{suffix})')
    lines.append(END_MARKER)
    return "\n".join(lines)


def _render_source(source: str, shortcuts: dict[str, str]) -> str:
    block = _render_block(shortcuts)
    managed = _managed_shortcuts(source)
    if managed is not None:
        start = source.index(START_MARKER)
        end = source.index(END_MARKER) + len(END_MARKER)
        return source[:start] + block + source[end:]
    start = source.index(LEGACY_START)
    end = source.index(LEGACY_END) + len(LEGACY_END)
    return source[:start] + block + source[end:]


def load_keybindings(
    root: Path | None = None,
    *,
    home: Path | None = None,
) -> tuple[Keybinding, ...]:
    """Read the live config when available; otherwise show the shipped defaults."""
    path = _config_path(root, home)
    if not path.exists():
        if root is None:
            raise KeybindingError("The active Hyprland configuration is not installed.")
        source = _read_source(path)
        shortcuts = _defaults(source)
    else:
        source = _read_source(path)
        shortcuts = _managed_shortcuts(source)
        if shortcuts is None:
            shortcuts = _defaults(source)
    return tuple(
        Keybinding(
            item.binding_id, shortcuts[item.binding_id], item.action, item.category
        )
        for item in SPECS
    )


def _atomic_write(path: Path, payload: bytes, mode: int) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = path.with_name(f"{path.name}.backup.{stamp}")
    suffix = 0
    while backup.exists() or backup.is_symlink():
        suffix += 1
        backup = path.with_name(f"{path.name}.backup.{stamp}.{suffix}")
    original = path.read_bytes()
    shutil.copy2(path, backup)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temp_name, mode)
        os.replace(temp_name, path)
        dir_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except Exception:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        if path.is_file() and not path.is_symlink():
            path.write_bytes(original)
        raise
    return backup


def _reload_hyprland(runner=subprocess.run) -> None:
    executable = shutil.which("hyprctl", path="/usr/bin:/bin")
    if not executable:
        raise KeybindingError("hyprctl is unavailable; open Settings inside the active Hyprland session.")
    env = {
        key: os.environ[key]
        for key in ("HOME", "XDG_RUNTIME_DIR", "WAYLAND_DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE")
        if key in os.environ
    }
    env.update({"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"})
    try:
        result = runner(
            [executable, "reload"], stdin=subprocess.DEVNULL,
            capture_output=True, text=True, timeout=10, check=False,
            shell=False, env=env,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise KeybindingError("Hyprland did not complete the keybinding reload.") from exc
    if result.returncode != 0:
        detail = " ".join((result.stderr or result.stdout).split())[:240]
        raise KeybindingError(detail or "Hyprland rejected the updated keybindings.")


def apply_binding(
    binding_id: str,
    shortcut: str,
    root: Path | None = None,
    *,
    home: Path | None = None,
    runner=subprocess.run,
) -> str:
    """Change one supported action; save a backup, reload, and roll back on failure."""
    if binding_id not in SPEC_BY_ID:
        raise KeybindingError("That keybinding action is not editable.")
    path = _config_path(root, home)
    source = _read_source(path)
    shortcuts = _managed_shortcuts(source)
    if shortcuts is None:
        shortcuts = _defaults(source)
    shortcuts[binding_id] = _validate_shortcut(shortcut, binding_id)
    if len(set(value.casefold() for value in shortcuts.values())) != len(shortcuts):
        raise KeybindingError("That shortcut is already assigned to another action.")
    rendered = _render_source(source, shortcuts).encode("utf-8")
    mode = stat.S_IMODE(path.stat().st_mode)
    original = path.read_bytes()
    backup = _atomic_write(path, rendered, mode)
    try:
        _reload_hyprland(runner)
    except Exception as exc:
        fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.rollback.", dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(original)
                stream.flush()
                os.fsync(stream.fileno())
            os.chmod(temp_name, mode)
            os.replace(temp_name, path)
        finally:
            try:
                os.unlink(temp_name)
            except FileNotFoundError:
                pass
        try:
            _reload_hyprland(runner)
        except Exception:
            pass
        raise KeybindingError(f"Keybinding update was rolled back: {exc}") from exc
    return f"Saved and reloaded. Backup: {backup.name}"


def filter_keybindings(
    bindings: tuple[Keybinding, ...] | list[Keybinding],
    query: str,
) -> tuple[Keybinding, ...]:
    """Case-insensitive search across shortcut, action and category."""
    needle = query.casefold().strip()
    if not needle:
        return tuple(bindings)
    return tuple(
        item for item in bindings
        if needle in " ".join((item.shortcut, item.action, item.category)).casefold()
    )
, source, re.MULTILINE)
        if match is None:
            raise KeybindingError(f"The {variable} command declaration is not recognized.")
        values[variable] = match.group(1)
    return values


def _items(shortcuts: dict[str, str], source: str) -> tuple[Keybinding, ...]:
    commands = _command_labels(source)
    labels = {
        "terminal": f"Open terminal ({commands['terminal']})",
        "file-manager": f"Open file manager ({commands['fileManager']})",
        "launcher": f"Open application launcher ({commands['menu']})",
    }
    return tuple(
        Keybinding(
            item.binding_id,
            shortcuts[item.binding_id],
            labels.get(item.binding_id, item.action),
            item.category,
        )
        for item in SPECS
    )


def _render_block(shortcuts: dict[str, str]) -> str:
    lines = [
        START_MARKER,
        "-- Generated from validated Settings values. Edits are backed up and reloaded transactionally.",
    ]
    for item in SPECS:
        shortcut = shortcuts[item.binding_id]
        lines.append(f"-- @ouroboros-binding {item.binding_id}: {shortcut}")
        suffix = ", { mouse = true }" if item.mouse else ""
        lines.append(f'hl.bind("{shortcut}", {item.lua_action}{suffix})')
    lines.append(END_MARKER)
    return "\n".join(lines)


def _render_source(source: str, shortcuts: dict[str, str]) -> str:
    block = _render_block(shortcuts)
    managed = _managed_shortcuts(source)
    if managed is not None:
        start = source.index(START_MARKER)
        end = source.index(END_MARKER) + len(END_MARKER)
        return source[:start] + block + source[end:]
    start = source.index(LEGACY_START)
    end = source.index(LEGACY_END) + len(LEGACY_END)
    return source[:start] + block + source[end:]


def load_keybindings(
    root: Path | None = None,
    *,
    home: Path | None = None,
) -> tuple[Keybinding, ...]:
    """Read the live config when available; otherwise show the shipped defaults."""
    path = _config_path(root, home)
    if not path.exists():
        if root is None:
            raise KeybindingError("The active Hyprland configuration is not installed.")
        source = _read_source(path)
        shortcuts = _defaults(source)
    else:
        source = _read_source(path)
        shortcuts = _managed_shortcuts(source)
        if shortcuts is None:
            shortcuts = _defaults(source)
    return tuple(
        Keybinding(
            item.binding_id, shortcuts[item.binding_id], item.action, item.category
        )
        for item in SPECS
    )


def _atomic_write(path: Path, payload: bytes, mode: int) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = path.with_name(f"{path.name}.backup.{stamp}")
    suffix = 0
    while backup.exists() or backup.is_symlink():
        suffix += 1
        backup = path.with_name(f"{path.name}.backup.{stamp}.{suffix}")
    original = path.read_bytes()
    shutil.copy2(path, backup)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temp_name, mode)
        os.replace(temp_name, path)
        dir_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except Exception:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        if path.is_file() and not path.is_symlink():
            path.write_bytes(original)
        raise
    return backup


def _reload_hyprland(runner=subprocess.run) -> None:
    executable = shutil.which("hyprctl", path="/usr/bin:/bin")
    if not executable:
        raise KeybindingError("hyprctl is unavailable; open Settings inside the active Hyprland session.")
    env = {
        key: os.environ[key]
        for key in ("HOME", "XDG_RUNTIME_DIR", "WAYLAND_DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE")
        if key in os.environ
    }
    env.update({"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"})
    try:
        result = runner(
            [executable, "reload"], stdin=subprocess.DEVNULL,
            capture_output=True, text=True, timeout=10, check=False,
            shell=False, env=env,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise KeybindingError("Hyprland did not complete the keybinding reload.") from exc
    if result.returncode != 0:
        detail = " ".join((result.stderr or result.stdout).split())[:240]
        raise KeybindingError(detail or "Hyprland rejected the updated keybindings.")


def apply_binding(
    binding_id: str,
    shortcut: str,
    root: Path | None = None,
    *,
    home: Path | None = None,
    runner=subprocess.run,
) -> str:
    """Change one supported action; save a backup, reload, and roll back on failure."""
    if binding_id not in SPEC_BY_ID:
        raise KeybindingError("That keybinding action is not editable.")
    path = _config_path(root, home)
    source = _read_source(path)
    shortcuts = _managed_shortcuts(source)
    if shortcuts is None:
        shortcuts = _defaults(source)
    shortcuts[binding_id] = _validate_shortcut(shortcut, binding_id)
    if len(set(value.casefold() for value in shortcuts.values())) != len(shortcuts):
        raise KeybindingError("That shortcut is already assigned to another action.")
    rendered = _render_source(source, shortcuts).encode("utf-8")
    mode = stat.S_IMODE(path.stat().st_mode)
    original = path.read_bytes()
    backup = _atomic_write(path, rendered, mode)
    try:
        _reload_hyprland(runner)
    except Exception as exc:
        fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.rollback.", dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(original)
                stream.flush()
                os.fsync(stream.fileno())
            os.chmod(temp_name, mode)
            os.replace(temp_name, path)
        finally:
            try:
                os.unlink(temp_name)
            except FileNotFoundError:
                pass
        try:
            _reload_hyprland(runner)
        except Exception:
            pass
        raise KeybindingError(f"Keybinding update was rolled back: {exc}") from exc
    return f"Saved and reloaded. Backup: {backup.name}"


def filter_keybindings(
    bindings: tuple[Keybinding, ...] | list[Keybinding],
    query: str,
) -> tuple[Keybinding, ...]:
    """Case-insensitive search across shortcut, action and category."""
    needle = query.casefold().strip()
    if not needle:
        return tuple(bindings)
    return tuple(
        item for item in bindings
        if needle in " ".join((item.shortcut, item.action, item.category)).casefold()
    )
