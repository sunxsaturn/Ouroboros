#!/usr/bin/env python3
"""Local-folder wallpaper rotation with a stable, wallpaper-independent desktop theme."""
from __future__ import annotations
import argparse, colorsys, fcntl, json, math, os, random, re, shutil, stat, subprocess, sys, tempfile, time
from contextlib import contextmanager
from pathlib import Path

SCRIPT_ROOT=Path(__file__).resolve().parents[1]
if str(SCRIPT_ROOT) not in sys.path: sys.path.insert(0,str(SCRIPT_ROOT))
from settings import appearance, waybar as waybar_settings  # noqa: E402
import brand_palette  # noqa: E402
import brand_cursor  # noqa: E402
import accent_policy  # noqa: E402
EXTENSIONS={".png",".jpg",".jpeg",".webp",".avif",".gif"}
SDDM_SNAPSHOT_DIR = Path("/var/lib/sddm/ouroboros")
FIELDS={"folder","interval_seconds","order","active","current","next_change","history","last_error"}

class WallpaperError(RuntimeError): pass

def defaults():
    return {"schema":2,"folder":"","interval_seconds":60,"order":"sequential","active":False,
            "current":"","next_change":0,"history":[],"last_error":""}

def normalize(value):
    if not isinstance(value,dict) or value.get("schema") not in {1,2} or set(value)-{"schema"}!=FIELDS:
        raise WallpaperError("Wallpaper preferences contain missing or unknown fields.")
    out=defaults(); out.update(value)
    # Schema 1 shipped with a 15-minute first-run default. Migrate only that
    # untouched default; deliberately selected intervals remain unchanged.
    if value.get("schema")==1 and out["interval_seconds"]==900:
        out["interval_seconds"]=60
    out["schema"]=2
    n=out["interval_seconds"]
    if isinstance(n,bool) or not isinstance(n,int) or not 60<=n<=86400:
        raise WallpaperError("Rotation interval must be between 1 minute and 24 hours.")
    if out["order"] not in {"sequential","random"}: raise WallpaperError("Choose Sequential or Random.")
    if not isinstance(out["active"],bool) or not isinstance(out["folder"],str): raise WallpaperError("Wallpaper state is invalid.")
    if not isinstance(out["current"],str) or not isinstance(out["last_error"],str): raise WallpaperError("Wallpaper state is invalid.")
    if isinstance(out["next_change"],bool) or not isinstance(out["next_change"],(int,float)) or out["next_change"]<0: raise WallpaperError("Next-change timestamp is invalid.")
    if not isinstance(out["history"],list) or len(out["history"])>50 or any(not isinstance(x,str) for x in out["history"]): raise WallpaperError("Wallpaper history is invalid.")
    out["next_change"]=int(out["next_change"]); return out

def _home(home=None):
    try: return (Path(home) if home is not None else Path.home()).resolve(strict=True)
    except OSError as exc: raise WallpaperError("User home is unavailable.") from exc

def _config_dir(home=None):
    root=_home(home); cfg=Path(os.environ.get("XDG_CONFIG_HOME",root/".config"))
    if not cfg.is_absolute(): raise WallpaperError("XDG_CONFIG_HOME must be absolute.")
    cfg=Path(os.path.abspath(cfg))
    if cfg==root or root not in cfg.parents: raise WallpaperError("Wallpaper state must stay inside the user's home.")
    current=root
    for part in cfg.relative_to(root).parts:
        current=current/part
        if current.is_symlink(): raise WallpaperError("Symlinks in the Wallpaper state path are refused.")
    return cfg/"arch-hyprland-desktop"

def preferences_path(home=None): return _config_dir(home)/"wallpaper.json"
def palette_path(home=None): return _config_dir(home)/"wallpaper-palette.json"
def accent_override_path(home=None): return _config_dir(home)/"accent-override.json"

def load_accent_override(home=None):
    raw = _read(accent_override_path(home))
    if raw is None:
        return None
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise WallpaperError("Saved accent selection is invalid.") from exc
    if not isinstance(value, dict) or set(value) != {"schema", "accent"} or value.get("schema") != 1:
        raise WallpaperError("Saved accent selection has an unsupported schema.")
    try:
        return accent_policy.validate_hex(value.get("accent"))
    except accent_policy.AccentColorError as exc:
        raise WallpaperError(str(exc)) from exc

@contextmanager
def _wallpaper_operation_lock(home=None):
    """Serialize wallpaper commits and palette publication across timer/UI processes."""
    state_dir = _config_dir(home)
    root = _home(home)
    current = root
    for part in state_dir.relative_to(root).parts:
        current = current / part
        if current.is_symlink():
            raise WallpaperError("Symlinks in the wallpaper operation lock path are refused.")
    state_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock_path = state_dir / "wallpaper-operation.lock"
    if lock_path.is_symlink():
        raise WallpaperError("The wallpaper operation lock must be a regular user file.")
    flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(lock_path, flags, 0o600)
    except OSError as exc:
        raise WallpaperError("Could not open the wallpaper operation lock safely.") from exc
    try:
        lock_info = os.fstat(descriptor)
        if not stat.S_ISREG(lock_info.st_mode) or lock_info.st_uid != os.getuid():
            raise WallpaperError("The wallpaper operation lock must be a regular file owned by this user.")
        os.fchmod(descriptor, 0o600)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX)
        except OSError as exc:
            raise WallpaperError("Could not acquire the wallpaper operation lock.") from exc
        yield
    finally:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_UN)
        finally:
            os.close(descriptor)



def _read(path):
    try: info=path.lstat()
    except FileNotFoundError: return None
    except OSError as exc: raise WallpaperError(f"Could not inspect {path.name}.") from exc
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode): raise WallpaperError(f"Unsafe state file: {path.name}.")
    try: return path.read_bytes()
    except OSError as exc: raise WallpaperError(f"Could not read {path.name}.") from exc

def _write(path,data,mode=0o600,home=None):
    root=_home(home); absolute=Path(os.path.abspath(path))
    if absolute==root or root not in absolute.parents: raise WallpaperError("State path is outside the user's home.")
    current=root
    for part in absolute.relative_to(root).parts[:-1]:
        current=current/part
        if current.is_symlink(): raise WallpaperError("Symlink in wallpaper state path.")
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    if path.is_symlink() or (path.exists() and not path.is_file()): raise WallpaperError("Refusing unsafe state-file replacement.")
    if path.exists() and path.read_bytes()==data: return
    fd,tmp=tempfile.mkstemp(prefix=f".{path.name}.",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as stream: stream.write(data); stream.flush(); os.fsync(stream.fileno())
        os.chmod(tmp,mode); os.replace(tmp,path)
        dfd=os.open(path.parent,os.O_RDONLY|getattr(os,"O_DIRECTORY",0))
        try: os.fsync(dfd)
        finally: os.close(dfd)
    finally:
        try: os.unlink(tmp)
        except FileNotFoundError: pass

def save_preferences(value,home=None):
    p=normalize(value)
    if p["folder"]: validate_folder(p["folder"])
    _write(preferences_path(home),(json.dumps(p,indent=2,sort_keys=True)+"\n").encode(),home=home); return p

def load_preferences(home=None):
    raw=_read(preferences_path(home))
    if raw is None: return defaults()
    try:
        saved=json.loads(raw.decode("utf-8"))
        p=normalize(saved)
    except (UnicodeError,json.JSONDecodeError) as exc:
        raise WallpaperError("Saved Wallpaper preferences are invalid.") from exc
    if saved.get("schema")==1:
        if saved.get("interval_seconds")==900 and p["active"] and p["folder"]:
            p["next_change"]=int(time.time())+p["interval_seconds"]
        # Persist the schema upgrade once, including the 15-to-1-minute
        # migration, so every timer tick does not repeat the conversion.
        _write(
            preferences_path(home),
            (json.dumps(p, indent=2, sort_keys=True) + "\n").encode("utf-8"),
            home=home,
        )
    if p["folder"]:
        try:
            validate_folder(p["folder"])
        except WallpaperError as exc:
            # Persist the pause so remounting the volume cannot silently resume rotation.
            p["active"] = False
            p["next_change"] = 0
            p["last_error"] = f"Rotation paused: {exc}"
            _write(
                preferences_path(home),
                (json.dumps(p, indent=2, sort_keys=True) + "\n").encode("utf-8"),
                home=home,
            )
    return p

def clear_folder(home=None):
    """Remove the selected source and pause scheduling without changing the current desktop image."""
    with _wallpaper_operation_lock(home):
        prefs = load_preferences(home)
        prefs.update({
            "folder": "",
            "current": "",
            "history": [],
            "active": False,
            "next_change": 0,
            "last_error": "",
        })
        saved = save_preferences(prefs, home)
        try:
            _run(["systemctl", "--user", "disable", "--now", "arch-hyprland-wallpaper.timer"])
        except WallpaperError:
            # No active timer is a valid idempotent clear operation.
            pass
        return saved


def validate_folder(value):
    p=Path(value).expanduser()
    if not p.is_absolute(): raise WallpaperError("Choose an absolute local folder.")
    current=Path(p.anchor)
    for part in p.parts[1:]:
        current=current/part
        if current.is_symlink(): raise WallpaperError("Wallpaper folders reached through symlinks are refused.")
    try: resolved=p.resolve(strict=True)
    except OSError as exc: raise WallpaperError("The selected wallpaper folder is unavailable or unmounted.") from exc
    if not resolved.is_dir(): raise WallpaperError("Select an existing directory.")
    return resolved

def scan_folder(value):
    folder=validate_folder(value); images=[]
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                try:
                    if entry.is_symlink() or not entry.is_file(follow_symlinks=False): continue
                    p=Path(entry.path)
                    if p.suffix.lower() in EXTENSIONS and p.resolve(strict=True).parent==folder: images.append(p)
                except OSError: continue
    except OSError as exc: raise WallpaperError("Could not read the selected folder.") from exc
    return sorted(images,key=lambda p:p.name.casefold())

def _rgb(value):
    if not isinstance(value,str) or not re.fullmatch(r"#[0-9a-fA-F]{6}",value): raise WallpaperError("Invalid palette color.")
    return tuple(int(value[i:i+2],16) for i in (1,3,5))
def _hex(rgb): return "#{:02x}{:02x}{:02x}".format(*rgb)
def _lum(rgb):
    c=[]
    for x in rgb:
        x=x/255; c.append(x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4)
    return .2126*c[0]+.7152*c[1]+.0722*c[2]
def _contrast(a,b):
    hi,lo=sorted((_lum(a),_lum(b)),reverse=True); return (hi+.05)/(lo+.05)
def _blend(a,b,t): return tuple(round(x*(1-t)+y*t) for x,y in zip(a,b))
def _family(h):
    """Map accepted hues to stable buckets; yellow/orange/brown and pink are excluded."""
    return accent_policy.hue_family(h)

def palette_from_pixels(pixels, mode="dark", source=""):
    """Extract dominant chromatic accents from the actual wallpaper pixels.

    Eligible pixels are grouped by the permitted hue families, then ranked by
    both population and chroma. This avoids letting a huge low-saturation
    background or a noisy RGB quantization bin decide the desktop accent.
    """
    mode = "dark"
    groups = {}
    all_pixels = []
    for pixel in pixels:
        if len(pixel) != 3:
            continue
        try:
            rgb = tuple(max(0, min(255, int(channel))) for channel in pixel)
        except (TypeError, ValueError, OverflowError):
            continue
        all_pixels.append(rgb)
        hue, saturation, value = colorsys.rgb_to_hsv(*(channel / 255 for channel in rgb))
        family = _family(hue * 360)
        # Do not use near-gray, shadow-black, clipped highlights, or the
        # excluded yellow/orange/brown hue band as chromatic accent candidates.
        if family is None or saturation < 0.24 or value < 0.22 or value > 0.96:
            continue
        angle = hue * 2 * 3.141592653589793
        # Chroma receives a gentle weight, not an overwhelming multiplier:
        # a tiny saturated speck must not beat a broad, genuinely dominant hue.
        weight = (0.72 + 0.28 * saturation) * (0.88 + 0.12 * (1 - abs(value - 0.62)))
        item = groups.setdefault(
            family,
            {"weight": 0.0, "count": 0, "cos": 0.0, "sin": 0.0, "saturation": 0.0, "value": 0.0},
        )
        item["weight"] += weight
        item["count"] += 1
        item["cos"] += weight * math.cos(angle)
        item["sin"] += weight * math.sin(angle)
        item["saturation"] += weight * saturation
        item["value"] += weight * value

    ranked = sorted(
        groups.items(),
        key=lambda pair: (-pair[1]["weight"], ("red", "green", "cyan", "blue", "purple").index(pair[0])),
    )

    def family_color(item):
        total = item["weight"]
        hue = ( math.atan2(item["sin"], item["cos"]) / (2 * 3.141592653589793)) % 1.0
        saturation = item["saturation"] / total
        value = item["value"] / total
        return tuple(
            max(0, min(255, round(channel * 255)))
            for channel in colorsys.hsv_to_rgb(hue, saturation, value)
        )

    fallback = not ranked
    if ranked:
        accent = family_color(ranked[0][1])
        # Use a second image color only when it has a meaningful share of the
        # dominant chromatic signal; otherwise keep the theme visually unified.
        secondary = (
            family_color(ranked[1][1])
            if len(ranked) > 1 and ranked[1][1]["weight"] >= ranked[0][1]["weight"] * 0.22
            else accent
        )
    else:
        mean_luminance = (
            sum(_lum(pixel) for pixel in all_pixels) / len(all_pixels)
            if all_pixels else 0.5
        )
        shade = round(120 + 64 * mean_luminance)
        accent = (shade, shade, shade)
        secondary = (min(196, shade + 8),) * 3

    background = (12, 12, 12)
    foreground = (242, 242, 242)
    white = (255, 255, 255)
    nearblack = (8, 8, 8)
    text = white if _contrast(accent, white) >= _contrast(accent, nearblack) else nearblack
    focus = accent if _contrast(accent, background) >= 3 else _blend(accent, foreground, 0.3)
    return {
        "schema": 1,
        "source": source,
        "mode": "dark",
        "accent": _hex(accent),
        "secondary": _hex(secondary),
        "surface_tint": _hex(_blend(background, accent, 0.12)),
        "border": _hex(_blend(background, accent, 0.48)),
        "focus": _hex(focus),
        "foreground": _hex(foreground),
        "accent_foreground": _hex(text),
        "fallback_used": fallback,
    }


def palette_from_accent(value, source="manual-selection"):
    """Build a complete, contrast-aware palette from one explicitly chosen color."""
    try:
        accent_hex = accent_policy.validate_hex(value)
        accent = accent_policy.parse_hex(accent_hex)
    except accent_policy.AccentColorError as exc:
        raise WallpaperError(str(exc)) from exc
    hue, saturation, brightness = colorsys.rgb_to_hsv(*(channel / 255 for channel in accent))
    neutral = saturation < accent_policy.NEUTRAL_SATURATION
    # Preserve the selected hue exactly. A restrained, same-hue secondary gives
    # the desktop depth without introducing an unrelated color.
    secondary = accent
    if not neutral:
        secondary = tuple(
            max(0, min(255, round(channel * 255)))
            for channel in colorsys.hsv_to_rgb(
                hue, max(0.0, saturation * 0.82), min(0.96, brightness * 1.08)
            )
        )
    background = (12, 12, 12)
    foreground = (242, 242, 242)
    white, nearblack = (255, 255, 255), (8, 8, 8)
    accent_foreground = white if _contrast(accent, white) >= _contrast(accent, nearblack) else nearblack
    focus = accent
    if _contrast(focus, background) < 3.0:
        for step in range(1, 101):
            candidate = _blend(accent, foreground, step / 100)
            if _contrast(candidate, background) >= 3.0:
                focus = candidate
                break
    return {
        "schema": 1,
        "source": str(source)[:4096],
        "mode": "dark",
        "accent": _hex(accent),
        "secondary": _hex(secondary),
        "surface_tint": _hex(_blend(background, accent, 0.14)),
        "border": _hex(_blend(background, accent, 0.58)),
        "focus": _hex(focus),
        "foreground": _hex(foreground),
        "accent_foreground": _hex(accent_foreground),
        "fallback_used": neutral,
    }


def set_accent_color(value, home=None):
    """Persist a manual accent and apply it through every managed desktop consumer."""
    try:
        accent = accent_policy.validate_hex(value)
    except accent_policy.AccentColorError as exc:
        raise WallpaperError(str(exc)) from exc
    with _wallpaper_operation_lock(home):
        override = {"schema": 1, "accent": accent}
        _write(
            accent_override_path(home),
            (json.dumps(override, sort_keys=True) + "\\n").encode("utf-8"),
            home=home,
        )
        palette = palette_from_accent(accent)
        _write(
            palette_path(home),
            (json.dumps(palette, indent=2, sort_keys=True) + "\\n").encode("utf-8"),
            home=home,
        )
        failures = _publish_palette_consumers(palette, home)
    return {"palette": palette, "failures": failures}


def clear_accent_color(home=None):
    """Remove the manual override and resume the current wallpaper's own palette."""
    with _wallpaper_operation_lock(home):
        path = accent_override_path(home)
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise WallpaperError("Refusing an unsafe accent override file.")
        path.unlink(missing_ok=True)
        preferences = load_preferences(home)
        current = str(preferences.get("current", ""))
        if not current:
            raise WallpaperError("Apply a wallpaper before returning to automatic accent colors.")
        image = Path(current)
        if image.is_symlink() or not image.is_file():
            raise WallpaperError("The current wallpaper is no longer available.")
        failures = _update_wallpaper_palette(image, home)
        return {"palette": load_palette(home), "failures": failures}


def _mode():
    """The wallpaper accent pipeline always targets the Obsidian Dark surface."""
    return "dark"


def extract_palette(path, mode=None):
    p = Path(path)
    if p.is_symlink() or not p.is_file():
        raise WallpaperError("The selected image is no longer a regular file.")
    try:
        import gi
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf
        pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(p), 128, 128, True)
    except Exception as exc:
        raise WallpaperError(f"Could not decode {p.name} with installed image loaders.") from exc
    width, height, channels, rowstride = (
        pix.get_width(), pix.get_height(), pix.get_n_channels(), pix.get_rowstride()
    )
    data = pix.get_pixels()
    step_x = max(1, width // 96)
    step_y = max(1, height // 96)
    pixels = []
    for y in range(0, height, step_y):
        for x in range(0, width, step_x):
            offset = y * rowstride + x * channels
            if channels >= 4 and data[offset + 3] < 128:
                continue
            pixels.append((data[offset], data[offset + 1], data[offset + 2]))
    return palette_from_pixels(pixels, "dark", str(p.resolve()))

def load_palette(home=None):
    raw=_read(palette_path(home))
    if raw is None: return None
    try: value=json.loads(raw.decode("utf-8"))
    except (UnicodeError,json.JSONDecodeError) as exc: raise WallpaperError("Saved palette is invalid.") from exc
    if not isinstance(value,dict) or value.get("schema")!=1: raise WallpaperError("Saved palette schema is invalid.")
    return value

def _run(argv,timeout=20):
    exe=shutil.which(argv[0],path="/usr/bin:/bin")
    if not exe: raise WallpaperError(f"Required command unavailable: {argv[0]}.")
    env={"PATH":"/usr/bin:/bin"}
    for key in ("HOME","XDG_CONFIG_HOME","XDG_RUNTIME_DIR","WAYLAND_DISPLAY","DBUS_SESSION_BUS_ADDRESS"):
        if key in os.environ: env[key]=os.environ[key]
    try: r=subprocess.run([exe,*argv[1:]],stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=timeout,check=False,shell=False,env=env)
    except (OSError,subprocess.TimeoutExpired) as exc: raise WallpaperError(f"{argv[0]} did not complete.") from exc
    if r.returncode: raise WallpaperError(f"{argv[0]} failed: {(r.stderr or r.stdout).strip()[:220]}")

def _restore_file_snapshot(path: Path, original: bytes | None) -> None:
    if original is None:
        try:
            if path.is_symlink():
                raise WallpaperError(f"Refusing to remove a symlink during rollback: {path.name}.")
            path.unlink()
        except FileNotFoundError:
            pass
    else:
        _write(path, original)


def _publish_palette_consumers(palette: dict[str, object], home: Path | None) -> list[str]:
    """Update each accent consumer independently; one failure never blocks the others."""
    failures = []

    def apply_appearance() -> None:
        result = appearance.apply_wallpaper_palette(palette, root=SCRIPT_ROOT.parent)
        if isinstance(result, dict) and result.get("hyprland_update_error"):
            raise WallpaperError(str(result["hyprland_update_error"]))

    def apply_sddm_accent() -> None:
        if not _sync_sddm_accent_palette(palette):
            raise WallpaperError("The wallpaper accent snapshot could not be updated.")

    consumers = (
        # Recolor vector assets before reloading their consumers, otherwise
        # Waybar can reopen stale icon files and retain the previous palette.
        ("Arcana icons and crest", lambda: brand_palette.apply_wallpaper_palette(palette, home=home)),
        ("cursor theme", lambda: brand_cursor.apply_wallpaper_palette(palette, home=home)),
        ("desktop appearance", apply_appearance),
        ("Waybar", lambda: waybar_settings.apply_wallpaper_palette(palette, home=home)),
        ("SDDM login screen", apply_sddm_accent),
    )
    for name, apply in consumers:
        try:
            apply()
        except Exception as exc:
            failures.append(f"{name}: {exc}")
    return failures


# Retain the internal name used by rollback-oriented diagnostics in older builds.
_restore_palette_consumers = _publish_palette_consumers


def _update_wallpaper_palette(image: Path, home: Path | None = None) -> list[str]:
    """Synchronize the boot-safe greeter image and every wallpaper-derived consumer."""
    failures: list[str] = []
    # SDDM starts before the user session. Always refresh its local wallpaper
    # snapshot here so both manual refreshes and timed rotations prepare the
    # next greeter start without requiring the wallpaper volume at boot.
    if not _sync_sddm_background(image):
        failures.append("SDDM wallpaper snapshot could not be synchronized.")
    try:
        override = load_accent_override(home)
        palette = (
            palette_from_accent(override)
            if override is not None
            else extract_palette(image)
        )
    except Exception as exc:
        failures.append(f"palette extraction: {exc}")
        return failures
    try:
        payload = (json.dumps(palette, indent=2, sort_keys=True) + "\n").encode("utf-8")
        _write(palette_path(home), payload, home=home)
    except Exception as exc:
        failures.append(f"palette persistence: {exc}")
        return failures
    failures.extend(_publish_palette_consumers(palette, home))
    return failures


def refresh_current_palette(home: Path | None = None) -> list[str]:
    with _wallpaper_operation_lock(home):
        prefs = load_preferences(home)
        if not prefs["folder"] or not prefs["current"]:
            raise WallpaperError("No saved local wallpaper is available for accent extraction.")
        folder = validate_folder(prefs["folder"])
        image = Path(prefs["current"])
        if image.is_symlink() or not image.is_file() or image.parent != folder:
            raise WallpaperError("The saved wallpaper is unavailable or outside its selected folder.")
        failures = _update_wallpaper_palette(image, home)
        prefs["last_error"] = (
            "Wallpaper accent update incomplete: " + "; ".join(failures[:4])
            if failures else ""
        )
        try:
            save_preferences(prefs, home)
        except Exception as exc:
            if not failures:
                failures.append(f"diagnostics persistence: {exc}")
            else:
                failures.append(f"diagnostics persistence: {exc}")
        return failures


def _sync_sddm_accent_palette(palette: object) -> bool:
    """Publish only validated wallpaper accent tokens to the boot-safe SDDM snapshot."""
    target_dir = SDDM_SNAPSHOT_DIR
    target = target_dir / "accent.json"
    temporary = None
    try:
        if not target_dir.exists() and not target_dir.is_symlink():
            # SDDM's restricted snapshot directory is created by the optional
            # greeter helper. Its absence means there is no managed greeter to update.
            return True
        directory_info = target_dir.lstat()
        if (
            not stat.S_ISDIR(directory_info.st_mode)
            or directory_info.st_uid != 0
            or directory_info.st_mode & 0o002
        ):
            raise WallpaperError("SDDM accent snapshot directory is not safely root-owned.")
        if not isinstance(palette, dict) or palette.get("schema") != 1:
            raise WallpaperError("The wallpaper palette schema is invalid for SDDM.")
        accent = palette.get("accent")
        accent_foreground = palette.get("accent_foreground", "#ffffff")
        if (
            not isinstance(accent, str)
            or not re.fullmatch(r"#[0-9a-fA-F]{6}", accent)
            or not isinstance(accent_foreground, str)
            or not re.fullmatch(r"#[0-9a-fA-F]{6}", accent_foreground)
        ):
            raise WallpaperError("The wallpaper accent contains an invalid color token.")
        payload = (
            json.dumps(
                {
                    "schema": 1,
                    "accent": accent.lower(),
                    "accent_foreground": accent_foreground.lower(),
                },
                sort_keys=True,
            ) + "\n"
        ).encode("utf-8")
        if target.is_symlink() or (target.exists() and not target.is_file()):
            raise WallpaperError("Refusing an unsafe SDDM accent snapshot target.")
        descriptor, temporary = tempfile.mkstemp(prefix=".accent.", dir=target_dir)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o644)
        os.replace(temporary, target)
        temporary = None
        return True
    except (OSError, WallpaperError) as exc:
        print(f"Ouroboros: SDDM accent sync skipped: {exc}", file=sys.stderr)
        return False
    finally:
        if temporary:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass


def _sync_sddm_background(path):
    """Decode and publish a bounded PNG snapshot for the next SDDM greeter."""
    target_dir = SDDM_SNAPSHOT_DIR
    target = target_dir / "background.png"
    temporary = None
    try:
        if not target_dir.exists() and not target_dir.is_symlink():
            return True
        directory_info = target_dir.lstat()
        # The installer grants the desktop user a named write ACL. Linux exposes
        # the ACL mask in the group mode bits, so 0o022 would incorrectly reject
        # a safe 0775 mode where group:: remains read/execute-only. Reject only
        # world-writable snapshots; the helper resets group ACLs and grants the
        # named write ACL to the invoking desktop user alone.
        if (
            not stat.S_ISDIR(directory_info.st_mode)
            or directory_info.st_uid != 0
            or directory_info.st_gid != 0
            or directory_info.st_mode & 0o002
        ):
            raise WallpaperError("SDDM snapshot directory is not safely root-owned.")
        source = Path(path)
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
        descriptor = os.open(source, flags)
        try:
            info = os.fstat(descriptor)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != os.getuid()
                or info.st_size < 16
                or info.st_size > 20 * 1024 * 1024
            ):
                raise WallpaperError("Active wallpaper is not an eligible user-owned image (16 bytes–20 MiB).")
            data = bytearray()
            while len(data) <= 20 * 1024 * 1024:
                chunk = os.read(descriptor, min(1024 * 1024, 20 * 1024 * 1024 + 1 - len(data)))
                if not chunk:
                    break
                data.extend(chunk)
            after = os.fstat(descriptor)
            if (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns) != (
                after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns
            ):
                raise WallpaperError("Active wallpaper changed while being copied.")
        finally:
            os.close(descriptor)

        png_signature = bytes.fromhex("89504e470d0a1a0a")
        jpeg_signature = bytes.fromhex("ffd8ff")
        valid = (
            data.startswith(png_signature)
            or data.startswith(jpeg_signature)
            or (data.startswith(b"RIFF") and data[8:12] == b"WEBP")
            or data.startswith((b"GIF87a", b"GIF89a"))
            or (len(data) >= 12 and data[4:8] == b"ftyp" and data[8:12] in {b"avif", b"avis"})
        )
        if not valid:
            raise WallpaperError("Active wallpaper is not a supported PNG, JPEG, WebP, GIF or AVIF image.")
        if target.is_symlink() or (target.exists() and not target.is_file()):
            raise WallpaperError("Refusing an unsafe SDDM snapshot target.")

        try:
            import gi
            gi.require_version("GdkPixbuf", "2.0")
            from gi.repository import GdkPixbuf
            loader = GdkPixbuf.PixbufLoader()
            loader.write(bytes(data))
            loader.close()
            pixbuf = loader.get_pixbuf()
            if pixbuf is None:
                raise WallpaperError("The wallpaper decoder returned no image.")
            width, height = pixbuf.get_width(), pixbuf.get_height()
            if (
                width < 1 or height < 1 or width > 16384 or height > 16384
                or width * height > 50_000_000
            ):
                raise WallpaperError("Wallpaper dimensions exceed the SDDM snapshot safety limit.")
        except WallpaperError:
            raise
        except Exception as exc:
            raise WallpaperError(f"Could not safely decode the SDDM wallpaper: {exc}") from exc

        descriptor, temporary = tempfile.mkstemp(prefix=".background.", dir=target_dir)
        os.close(descriptor)
        if not pixbuf.savev(temporary, "png", [], []):
            raise WallpaperError("Could not encode the greeter wallpaper as PNG.")
        with open(temporary, "rb+") as stream:
            if stream.read(8) != png_signature:
                raise WallpaperError("The greeter background encoder did not produce a PNG.")
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o644)
        os.replace(temporary, target)
        temporary = None
        try:
            directory_fd = os.open(target_dir, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        except OSError:
            pass
        return True
    except (OSError, WallpaperError) as exc:
        print(f"Ouroboros: SDDM wallpaper sync skipped: {exc}", file=sys.stderr)
        return False
    finally:
        if temporary:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass


def _apply_one_locked(path,prefs,home=None,now=None,runner=None):
    folder=validate_folder(prefs["folder"])
    if path.parent!=folder or path.is_symlink() or not path.is_file():
        raise WallpaperError("Image is outside selected folder or unavailable.")
    # Palette publication follows the durable wallpaper commit and is best-effort.
    # The dedicated consumer updates avoid full compositor or panel restarts.
    run=runner or _run
    old_current=str(prefs.get("current",""))
    old_image=Path(old_current) if old_current else None
    if old_image is not None and (
        old_image.is_symlink() or not old_image.is_file() or old_image.parent!=folder
    ):
        old_image=None
    old_preferences_bytes=_read(preferences_path(home))

    updated=dict(prefs)
    history=list(prefs["history"])
    if old_current and old_current!=str(path):
        history=[old_current]+[x for x in history if x!=old_current]
    timestamp=int(time.time() if now is None else now)
    updated.update({
        "current":str(path),
        "history":history[:50],
        "next_change":timestamp+int(prefs["interval_seconds"]),
        "last_error":"",
    })

    same_image = old_current == str(path)
    wallpaper_attempted=False
    try:
        if not same_image:
            run(["systemctl","--user","start","arch-hyprland-awww.service"])
            wallpaper_attempted=True
            run(["awww","img","--transition-type","fade","--transition-duration","1.0","--resize","crop","--",str(path)])

        # Commit scheduling state first. Accent publication is a separate
        # best-effort phase and can never roll the image back.
        saved=save_preferences(updated,home)
        palette_failures = _update_wallpaper_palette(path, home)
        if palette_failures:
            saved["last_error"] = "Wallpaper accent update incomplete: " + "; ".join(palette_failures[:4])
            print("Ouroboros: " + saved["last_error"], file=sys.stderr)
            try:
                saved = save_preferences(saved, home)
            except Exception as diagnostic_error:
                print(f"Ouroboros: could not save palette diagnostics: {diagnostic_error}", file=sys.stderr)
        return saved
    except Exception as exc:
        rollback_failures=[]
        try:
            _restore_file_snapshot(preferences_path(home),old_preferences_bytes)
        except Exception as rollback_exc:
            rollback_failures.append(f"rotation state rollback: {rollback_exc}")

        if wallpaper_attempted and old_image is not None:
            try:
                run(["systemctl","--user","start","arch-hyprland-awww.service"])
                run(["awww","img","--transition-type","fade","--transition-duration","1.0","--resize","crop","--",str(old_image)])
            except Exception as rollback_exc:
                rollback_failures.append(f"wallpaper rollback: {rollback_exc}")

        detail=f"Wallpaper change was not committed: {exc}"
        if rollback_failures:
            detail += " Rollback requires attention: " + "; ".join(rollback_failures)
        raise WallpaperError(detail) from exc

def _apply_one(path,prefs,home=None,now=None,runner=None):
    with _wallpaper_operation_lock(home):
        latest = load_preferences(home)
        if latest.get("folder") == prefs.get("folder"):
            # Preserve a caller's intentional previous-navigation history slice,
            # but use the newest committed current image and rotation metadata.
            latest["history"] = list(prefs.get("history", latest["history"]))
            prefs = latest
        return _apply_one_locked(path,prefs,home,now,runner)


def apply_image(image,home=None,now=None,runner=None):
    """Apply one image chosen from the selected folder's preview gallery."""
    prefs=load_preferences(home)
    if not prefs["folder"]: raise WallpaperError("Choose a wallpaper folder first.")
    images=scan_folder(prefs["folder"])
    target=Path(image)
    if target not in images:
        raise WallpaperError("Choose an image directly inside the selected wallpaper folder.")
    return _apply_one(target,prefs,home,now,runner)


def choose_next(images,current,order,rng=None):
    if not images: raise WallpaperError("No supported images in selected folder.")
    if len(images)==1: return images[0]
    if order=="random": return (rng or random).choice([p for p in images if str(p)!=current])
    names=[str(p) for p in images]
    return images[(names.index(current)+1)%len(images)] if current in names else images[0]

def _restore_current_locked(home=None,runner=None,attempts=40,retry_delay=0.25):
    """Restore the saved image and synchronize its accents without advancing rotation."""
    prefs=load_preferences(home)
    if not prefs["folder"] or not prefs["current"]:
        return False
    folder=validate_folder(prefs["folder"])
    image=Path(prefs["current"])
    if image.is_symlink() or not image.is_file() or image.parent!=folder:
        return False
    if isinstance(attempts,bool) or not isinstance(attempts,int) or attempts<1:
        raise WallpaperError("Wallpaper daemon readiness attempts must be a positive integer.")
    run=runner or _run
    run(["systemctl","--user","start","arch-hyprland-awww.service"])
    last_error=None
    for attempt in range(attempts):
        try:
            run(["awww","query"])
            break
        except WallpaperError as exc:
            last_error=exc
            if attempt+1>=attempts:
                raise WallpaperError(
                    "The wallpaper daemon did not become ready during session startup."
                ) from last_error
            time.sleep(retry_delay)
    run([
        "awww","img","--transition-type","fade","--transition-duration","0.6",
        "--resize","crop","--",str(image)
    ])
    palette_failures = _update_wallpaper_palette(image, home)
    prefs["last_error"] = (
        "Wallpaper accent update incomplete: " + "; ".join(palette_failures[:4])
        if palette_failures else ""
    )
    if palette_failures:
        print("Ouroboros: " + prefs["last_error"], file=sys.stderr)
    try:
        save_preferences(prefs, home)
    except Exception as exc:
        print(f"Ouroboros: could not save palette diagnostics: {exc}", file=sys.stderr)
    return True

def restore_current(home=None,runner=None,attempts=40,retry_delay=0.25):
    with _wallpaper_operation_lock(home):
        return _restore_current_locked(home,runner,attempts,retry_delay)



def rotate(direction="next",home=None,now=None,runner=None):
    if direction not in {"next","previous"}: raise WallpaperError("Choose Next or Previous.")
    # Choose and commit under the same lock so timer and UI rotations cannot
    # select candidates from stale history or overwrite one another.
    with _wallpaper_operation_lock(home):
        prefs=load_preferences(home)
        if not prefs["folder"]: raise WallpaperError("Choose a folder first.")
        images=scan_folder(prefs["folder"])
        if not images: raise WallpaperError("The selected folder contains no supported images.")
        current=prefs["current"]; history=list(prefs["history"])
        if direction=="previous" and history:
            target=next((p for p in images if str(p)==history[0]),None)
            if target:
                return _apply_one_locked(
                    target, {**prefs, "history": history[1:]}, home, now, runner
                )
        target=choose_next(images,current,prefs["order"])
        errors=[]
        for candidate in [target]+[p for p in images if p!=target]:
            try:
                return _apply_one_locked(candidate,prefs,home,now,runner)
            except WallpaperError as exc:
                errors.append(f"{candidate.name}: {exc}")
        raise WallpaperError("No image could be applied. "+" | ".join(errors[:3]))

def default_wallpaper_directories(home=None):
    """Known local wallpaper folders, including stable and desktop-auto-mounted SSD paths."""
    root = _home(home)
    candidates = [
        Path("/mnt/SSD-SATA/Wallpapers Sun"),
        Path("/mnt/SSD SATA/Wallpapers Sun"),
        root / "Pictures" / "Wallpapers Sun",
        root / "Pictures" / "Wallpapers",
    ]
    # A removable volume can still be mounted by the desktop at /run/media
    # during the first install. Include only the current user's mount directory.
    username = os.environ.get("USER") or root.name
    for mount_root in (Path("/run/media") / username, Path("/media") / username):
        try:
            volumes = sorted(
                (item for item in mount_root.iterdir() if item.is_dir() and not item.is_symlink()),
                key=lambda item: item.name.casefold(),
            )
        except OSError:
            continue
        for volume in volumes:
            candidates.append(volume / "Wallpapers Sun")
    # Keep deterministic order and avoid duplicate entries.
    unique = []
    seen = set()
    for candidate in candidates:
        key = str(candidate)
        if key not in seen:
            seen.add(key)
            unique.append(candidate)
    return unique


def initialize_default_library(home=None, directories=None):
    """Select and activate a known local wallpaper library only on first run.

    Existing preferences, including an intentional empty/paused selection, are
    never changed. The first-run default is a one-minute random rotation.
    """
    if _read(preferences_path(home)) is not None:
        return False
    for candidate in (directories if directories is not None else default_wallpaper_directories(home)):
        try:
            folder = validate_folder(candidate)
            images = scan_folder(folder)
        except WallpaperError:
            continue
        if not images:
            continue
        prefs = defaults()
        prefs["folder"] = str(folder)
        prefs["interval_seconds"] = 60
        prefs["order"] = "random"
        save_preferences(prefs, home)
        # set_rotation_active applies the first image, starts awww, and enables
        # the user timer. On failure, the selected folder remains saved so the
        # user can retry from Wallpapers rather than losing the discovery.
        set_rotation_active(True, home)
        return True
    return False


def set_rotation_active(active,home=None):
    prefs=load_preferences(home)
    if active:
        if not prefs["folder"] or not scan_folder(prefs["folder"]):
            raise WallpaperError("Choose a folder containing images before starting rotation.")
        if not prefs["current"]:
            rotate("next",home)
        with _wallpaper_operation_lock(home):
            prefs=load_preferences(home)
            prefs["active"]=True
            if not prefs["next_change"]:
                prefs["next_change"]=int(time.time())+prefs["interval_seconds"]
            prefs["last_error"]=""
            save_preferences(prefs,home)
        try:
            _run(["systemctl","--user","import-environment","WAYLAND_DISPLAY","XDG_RUNTIME_DIR","HYPRLAND_INSTANCE_SIGNATURE"])
            _run(["systemctl","--user","daemon-reload"])
            _run(["systemctl","--user","start","arch-hyprland-awww.service"])
            _run(["systemctl","--user","enable","--now","arch-hyprland-wallpaper.timer"])
        except WallpaperError as exc:
            # Persist the reason so the next graphical login can distinguish a
            # transient daemon/DBus failure from a deliberate user pause.
            with _wallpaper_operation_lock(home):
                prefs=load_preferences(home)
                prefs["active"]=False
                prefs["last_error"]=f"Rotation paused: {exc}"
                save_preferences(prefs,home)
            raise
    else:
        with _wallpaper_operation_lock(home):
            prefs=load_preferences(home)
            prefs["active"]=False
            prefs["next_change"]=0
            prefs["last_error"]=""
            save_preferences(prefs,home)
            _run(["systemctl","--user","disable","--now","arch-hyprland-wallpaper.timer"])
    return prefs

def _rotate_locked(direction="next",home=None,now=None,runner=None):
    if direction not in {"next","previous"}: raise WallpaperError("Choose Next or Previous.")
    prefs=load_preferences(home)
    if not prefs["folder"]: raise WallpaperError("Choose a folder first.")
    images=scan_folder(prefs["folder"])
    if not images: raise WallpaperError("The selected folder contains no supported images.")
    current=prefs["current"]; history=list(prefs["history"])
    if direction=="previous" and history:
        target=next((p for p in images if str(p)==history[0]),None)
        if target:
            return _apply_one_locked(
                target, {**prefs, "history": history[1:]}, home, now, runner
            )
    target=choose_next(images,current,prefs["order"])
    errors=[]
    for candidate in [target]+[p for p in images if p!=target]:
        try:
            return _apply_one_locked(candidate,prefs,home,now,runner)
        except WallpaperError as exc:
            errors.append(f"{candidate.name}: {exc}")
    raise WallpaperError("No image could be applied. "+" | ".join(errors[:3]))


def rotate(direction="next",home=None,now=None,runner=None):
    with _wallpaper_operation_lock(home):
        return _rotate_locked(direction,home,now,runner)


def _retry_pending_palette_update(prefs, home=None) -> bool:
    """Retry failed accent consumers without changing the committed wallpaper or schedule."""
    if not str(prefs.get("last_error", "")).startswith("Wallpaper accent update incomplete:"):
        return False
    if not prefs.get("current") or not prefs.get("folder"):
        return False

    failures: list[str]
    try:
        folder = validate_folder(str(prefs["folder"]))
        candidate = Path(str(prefs["current"]))
        if not candidate.is_absolute() or candidate.is_symlink():
            raise WallpaperError("The saved wallpaper path is not a safe absolute file.")
        image = candidate.resolve(strict=True)
        if image.parent != folder or not image.is_file() or image.suffix.lower() not in EXTENSIONS:
            raise WallpaperError("The saved wallpaper is unavailable inside the selected folder.")
        failures = _update_wallpaper_palette(image, home)
    except Exception as exc:
        # The timer is a recovery path: record the reason and keep the timer alive.
        failures = [f"retry: {type(exc).__name__}: {exc}"]

    prefs["last_error"] = (
        "Wallpaper accent update incomplete: " + "; ".join(failures[:4])
        if failures else ""
    )
    save_preferences(prefs, home)
    return not failures


def tick(home=None,now=None,runner=None):
    with _wallpaper_operation_lock(home):
        prefs=load_preferences(home)
        if not prefs["active"]:
            if str(prefs.get("last_error", "")).startswith("Rotation paused:"):
                try:
                    _run(["systemctl", "--user", "disable", "--now", "arch-hyprland-wallpaper.timer"])
                except WallpaperError:
                    pass
            return False
        if (
            not os.environ.get("WAYLAND_DISPLAY")
            or not os.environ.get("XDG_RUNTIME_DIR")
        ):
            return False

        # A previous wallpaper commit remains authoritative. Retry only its failed
        # accent consumers on each timer tick; do not re-apply the image or advance
        # its schedule. A failure stays visible and is retried on a later tick.
        if str(prefs.get("last_error", "")).startswith("Wallpaper accent update incomplete:"):
            _retry_pending_palette_update(prefs, home)

        ts=int(time.time() if now is None else now)
        if ts<int(prefs["next_change"]):
            return False
        try:
            _rotate_locked("next",home,ts,runner)
            return True
        except WallpaperError as exc:
            prefs=load_preferences(home)
            prefs["last_error"]=str(exc)
            prefs["next_change"]=ts+300
            if not prefs["folder"]:
                prefs["active"]=False
            save_preferences(prefs,home)
            return False

def main():
    parser=argparse.ArgumentParser(description="Local wallpaper rotation")
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--tick",action="store_true"); group.add_argument("--next",action="store_true"); group.add_argument("--previous",action="store_true"); group.add_argument("--restore",action="store_true"); group.add_argument("--sync-sddm",action="store_true"); group.add_argument("--initialize",action="store_true"); group.add_argument("--refresh-palette",action="store_true")
    args=parser.parse_args()
    try:
        if args.refresh_palette:
            failures = refresh_current_palette()
            if failures:
                raise WallpaperError("Wallpaper accent update incomplete: " + "; ".join(failures[:4]))
            print("Wallpaper-derived accents synchronized across Ouroboros.")
        elif args.initialize:
            initialized = initialize_default_library()
            print("Default wallpaper library selected and one-minute rotation enabled." if initialized else "No new default wallpaper library was selected; existing preferences were preserved or no known folder was available.")
        elif args.sync_sddm:
            prefs=load_preferences()
            if not prefs["folder"] or not prefs["current"]:
                raise WallpaperError("No saved wallpaper is available to sync to SDDM.")
            folder=validate_folder(prefs["folder"]); image=Path(prefs["current"])
            if image.is_symlink() or not image.is_file() or image.parent!=folder:
                raise WallpaperError("The saved wallpaper is unavailable or outside its selected folder.")
            failures = _update_wallpaper_palette(image)
            if failures:
                raise WallpaperError(
                    "SDDM and wallpaper consumers could not be synchronized: "
                    + "; ".join(failures[:4])
                )
            print(f"SDDM wallpaper, accent, crest and cursor snapshots updated: {image.name}")
        elif args.tick: tick()
        elif args.restore:
            if not restore_current():
                print("No saved local wallpaper is available to restore.")
        else: rotate("next" if args.next else "previous")
        return 0
    except WallpaperError as exc:
        print(f"Wallpaper: {exc}",file=sys.stderr); return 1
if __name__=="__main__": raise SystemExit(main())
