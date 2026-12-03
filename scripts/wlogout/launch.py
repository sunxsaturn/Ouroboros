#!/usr/bin/env python3
"""Launch wlogout with colors derived from the current Ouroboros wallpaper."""
from __future__ import annotations
import os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
from wallpaper import engine

COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
NEUTRAL = {"accent":"#888888","accent_foreground":"#080808","foreground":"#f2f2f2","surface_tint":"#242424","border":"#555555"}

def publish_style(home: Path) -> Path:
    config_value = os.environ.get("XDG_CONFIG_HOME")
    config_home = Path(config_value) if config_value else home / ".config"
    if not config_home.is_absolute():
        raise RuntimeError("XDG_CONFIG_HOME must be absolute.")
    config_home = Path(os.path.abspath(config_home))
    if config_home == Path("/mnt/storage") or Path("/mnt/storage") in config_home.parents:
        raise RuntimeError("The protected /mnt/storage path cannot be used.")
    if config_home == home or home not in config_home.parents:
        raise RuntimeError("wlogout configuration must remain inside the home directory.")
    current = home
    for part in config_home.relative_to(home).parts:
        current = current / part
        if current.is_symlink():
            raise RuntimeError("Symlinks in the wlogout configuration path are refused.")
    target_dir = config_home / "wlogout"
    target_dir.mkdir(parents=True, exist_ok=True, mode=0o755)
    if target_dir.is_symlink():
        raise RuntimeError("A symlinked wlogout configuration directory is refused.")
    target = target_dir / "style.css"
    if target.is_symlink() or (target.exists() and not target.is_file()):
        raise RuntimeError("The wlogout stylesheet must be a regular file.")
    tokens = dict(NEUTRAL)
    try:
        palette = engine.load_palette(home)
    except Exception:
        palette = None
    if isinstance(palette, dict):
        for key in tokens:
            value = palette.get(key)
            if isinstance(value, str) and COLOR.fullmatch(value):
                tokens[key] = value
    style = (ROOT / "config/wlogout/style.css").read_text(encoding="utf-8")
    for key, value in tokens.items():
        style = style.replace("@" + key.upper() + "@", value)
    fd, temporary = tempfile.mkstemp(prefix=".style.css.", dir=target_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(style); stream.flush(); os.fsync(stream.fileno())
        os.chmod(temporary, 0o644)
        os.replace(temporary, target)
    finally:
        try: os.unlink(temporary)
        except FileNotFoundError: pass
    return target

def main() -> int:
    executable = shutil.which("wlogout", path="/usr/bin:/bin")
    if not executable:
        print("wlogout is not installed; update the Ouroboros base packages first.", file=sys.stderr)
        return 1
    home = Path.home().resolve(strict=True)
    try:
        style = publish_style(home)
        layout = ROOT / "config/wlogout/layout"
        if layout.is_symlink() or not layout.is_file():
            raise RuntimeError("The shipped wlogout layout is missing or unsafe.")
        return subprocess.run([executable, "-p", "layer-shell", "-l", str(layout), "-C", str(style)],
                              stdin=subprocess.DEVNULL, check=False, shell=False).returncode
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"Could not open the Ouroboros power menu: {exc}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
