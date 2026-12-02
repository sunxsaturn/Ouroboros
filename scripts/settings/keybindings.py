"""Read-only parser for the shipped Hyprland keyboard shortcuts."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import stat


class KeybindingError(ValueError):
    """Raised when the tracked shortcut configuration is not recognized safely."""


@dataclass(frozen=True, slots=True)
class Keybinding:
    shortcut: str
    action: str
    category: str


_ALLOWED_MODIFIERS = {
    "SUPER", "ALT", "CTRL", "SHIFT",
    "SUPER_ALT", "SUPER_CTRL", "SUPER_SHIFT",
    "CTRL_ALT", "CTRL_SHIFT", "ALT_SHIFT",
}
_APP_BINDINGS = (
    ("Q", "terminal", "Open terminal", "Applications"),
    ("E", "fileManager", "Open file manager", "Applications"),
    ("R", "menu", "Open application launcher", "Applications"),
)
_FOCUS_DIRECTIONS = ("left", "right", "up", "down")


def _one(pattern: str, source: str, description: str, flags: int = re.MULTILINE) -> re.Match:
    matches = list(re.finditer(pattern, source, flags))
    if len(matches) != 1:
        raise KeybindingError(f"Expected exactly one supported {description} declaration.")
    return matches[0]


def _variable(source: str, name: str) -> str:
    match = _one(
        rf'^\s*local\s+{re.escape(name)}\s*=\s*"([A-Za-z0-9_.+-]+)"\s*$',
        source,
        f"{name} variable",
    )
    return match.group(1)


def load_keybindings(root: Path | None = None) -> tuple[Keybinding, ...]:
    """Read and validate the tracked profile; never execute or modify Lua."""
    project_root = Path(root) if root is not None else Path(__file__).resolve().parents[2]
    config = project_root / "config" / "hyprland" / "hyprland.lua"
    try:
        info = config.lstat()
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
            raise KeybindingError("The Hyprland configuration must be a regular, non-symlink file.")
        if info.st_size > 256_000:
            raise KeybindingError("The Hyprland configuration exceeds the safe size limit.")
        source = config.read_text(encoding="utf-8")
    except OSError as exc:
        raise KeybindingError(f"Cannot read the tracked Hyprland configuration: {exc}") from exc
    if "\x00" in source:
        raise KeybindingError("The Hyprland configuration contains a NUL byte.")

    modifier = _one(
        r'^\s*local\s+mainMod\s*=\s*"([A-Z][A-Z0-9_]*)"\s*$',
        source,
        "main modifier",
    ).group(1)
    if modifier not in _ALLOWED_MODIFIERS:
        raise KeybindingError(f"Unsupported main modifier: {modifier}")

    variables = {name: _variable(source, name) for name in ("terminal", "fileManager", "menu")}
    result: list[Keybinding] = []
    for key, variable, label, category in _APP_BINDINGS:
        _one(
            rf'^\s*hl\.bind\(mainMod\s*\.\.\s*" \+ {key}",\s*'
            rf'hl\.dsp\.exec_cmd\({variable}\)\)\s*$',
            source,
            f"{label.lower()} binding",
        )
        result.append(Keybinding(
            f"{modifier} + {key}",
            f"{label} ({variables[variable]})",
            category,
        ))

    _one(
        r'^\s*hl\.bind\(mainMod\s*\.\.\s*" \+ C",\s*hl\.dsp\.window\.close\(\)\)\s*$',
        source,
        "close-window binding",
    )
    _one(
        r'^\s*hl\.bind\(mainMod\s*\.\.\s*" \+ V",\s*'
        r'hl\.dsp\.window\.float\(\{\s*action\s*=\s*"toggle"\s*\}\)\)\s*$',
        source,
        "floating-window binding",
    )
    result.extend((
        Keybinding(f"{modifier} + C", "Close active window", "Window management"),
        Keybinding(f"{modifier} + V", "Toggle floating window", "Window management"),
    ))

    for direction in _FOCUS_DIRECTIONS:
        _one(
            rf'^\s*hl\.bind\(mainMod\s*\.\.\s*" \+ {direction}",\s*'
            rf'hl\.dsp\.focus\(\{{\s*direction\s*=\s*"{direction}"\s*\}}\)\)\s*$',
            source,
            f"{direction} focus binding",
        )
        result.append(Keybinding(
            f"{modifier} + {direction.title()}",
            f"Focus window {direction}",
            "Focus navigation",
        ))

    screenshot_bindings = (
        (
            r'^\s*hl\.bind\("Print",\s*hl\.dsp\.exec_cmd\("hyprshot -m output -m active"\)\)\s*$',
            "Print", "Capture active monitor", "Screenshots",
        ),
        (
            r'^\s*hl\.bind\(mainMod\s*\.\.\s*" \+ Print",\s*'
            r'hl\.dsp\.exec_cmd\("hyprshot -m window -m active"\)\)\s*$',
            f"{modifier} + Print", "Capture active window", "Screenshots",
        ),
        (
            r'^\s*hl\.bind\(mainMod\s*\.\.\s*" \+ SHIFT \+ Print",\s*'
            r'hl\.dsp\.exec_cmd\("hyprshot -m region"\)\)\s*$',
            f"{modifier} + SHIFT + Print", "Select screenshot region", "Screenshots",
        ),
    )
    for pattern, shortcut, action, category in screenshot_bindings:
        _one(pattern, source, f"{action.lower()} binding")
        result.append(Keybinding(shortcut, action, category))

    mouse_bindings = (
        (
            r'^\s*hl\.bind\(mainMod\s*\.\.\s*" \+ mouse:272",\s*'
            r'hl\.dsp\.window\.drag\(\),\s*\{\s*mouse\s*=\s*true\s*\}\)\s*
        r'^\s*for\s+i\s*=\s*1\s*,\s*10\s+do\s*\n'
        r'\s*local\s+key\s*=\s*i\s*%\s*10\s*\n'
        r'\s*hl\.bind\(mainMod\s*\.\.\s*" \+ " \.\. key,\s*'
        r'hl\.dsp\.focus\(\{\s*workspace\s*=\s*i\s*\}\)\)\s*\n'
        r'\s*hl\.bind\(mainMod\s*\.\.\s*" \+ SHIFT \+ " \.\. key,\s*'
        r'hl\.dsp\.window\.move\(\{\s*workspace\s*=\s*i\s*\}\)\)\s*\n'
        r'\s*end\s*$'
    )
    _one(loop, source, "workspace shortcut loop")
    for number in range(1, 11):
        key = str(number % 10)
        result.append(Keybinding(
            f"{modifier} + {key}",
            f"Switch to workspace {number}",
            "Workspaces",
        ))
        result.append(Keybinding(
            f"{modifier} + SHIFT + {key}",
            f"Move active window to workspace {number}",
            "Workspaces",
        ))

    if len(result) != 34 or len({item.shortcut for item in result}) != 34:
        raise KeybindingError("The supported shortcut set is incomplete or contains duplicates.")
    return tuple(result)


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
,
            f"{modifier} + Left Mouse Button",
            "Move window within the workspace",
            "Window management",
        ),
        (
            r'^\s*hl\.bind\(mainMod\s*\.\.\s*" \+ mouse:273",\s*'
            r'hl\.dsp\.window\.resize\(\),\s*\{\s*mouse\s*=\s*true\s*\}\)\s*
        r'^\s*for\s+i\s*=\s*1\s*,\s*10\s+do\s*\n'
        r'\s*local\s+key\s*=\s*i\s*%\s*10\s*\n'
        r'\s*hl\.bind\(mainMod\s*\.\.\s*" \+ " \.\. key,\s*'
        r'hl\.dsp\.focus\(\{\s*workspace\s*=\s*i\s*\}\)\)\s*\n'
        r'\s*hl\.bind\(mainMod\s*\.\.\s*" \+ SHIFT \+ " \.\. key,\s*'
        r'hl\.dsp\.window\.move\(\{\s*workspace\s*=\s*i\s*\}\)\)\s*\n'
        r'\s*end\s*$'
    )
    _one(loop, source, "workspace shortcut loop")
    for number in range(1, 11):
        key = str(number % 10)
        result.append(Keybinding(
            f"{modifier} + {key}",
            f"Switch to workspace {number}",
            "Workspaces",
        ))
        result.append(Keybinding(
            f"{modifier} + SHIFT + {key}",
            f"Move active window to workspace {number}",
            "Workspaces",
        ))

    if len(result) != 32 or len({item.shortcut for item in result}) != 32:
        raise KeybindingError("The supported shortcut set is incomplete or contains duplicates.")
    return tuple(result)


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
,
            f"{modifier} + Right Mouse Button",
            "Resize active window",
            "Window management",
        ),
    )
    for pattern, shortcut, action, category in mouse_bindings:
        _one(pattern, source, f"{action.lower()} mouse binding")
        result.append(Keybinding(shortcut, action, category))

    loop = (
        r'^\s*for\s+i\s*=\s*1\s*,\s*10\s+do\s*\n'
        r'\s*local\s+key\s*=\s*i\s*%\s*10\s*\n'
        r'\s*hl\.bind\(mainMod\s*\.\.\s*" \+ " \.\. key,\s*'
        r'hl\.dsp\.focus\(\{\s*workspace\s*=\s*i\s*\}\)\)\s*\n'
        r'\s*hl\.bind\(mainMod\s*\.\.\s*" \+ SHIFT \+ " \.\. key,\s*'
        r'hl\.dsp\.window\.move\(\{\s*workspace\s*=\s*i\s*\}\)\)\s*\n'
        r'\s*end\s*$'
    )
    _one(loop, source, "workspace shortcut loop")
    for number in range(1, 11):
        key = str(number % 10)
        result.append(Keybinding(
            f"{modifier} + {key}",
            f"Switch to workspace {number}",
            "Workspaces",
        ))
        result.append(Keybinding(
            f"{modifier} + SHIFT + {key}",
            f"Move active window to workspace {number}",
            "Workspaces",
        ))

    if len(result) != 32 or len({item.shortcut for item in result}) != 32:
        raise KeybindingError("The supported shortcut set is incomplete or contains duplicates.")
    return tuple(result)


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
