"""Safe user-level SwayNC visual preferences inside the central Settings app."""
from __future__ import annotations
import json
import os
from pathlib import Path
import re
import stat
import subprocess
from settings import appearance

SCHEMA = 1
FIELDS = {"corner_radius", "border_width", "padding", "font_size", "spacing", "background_opacity"}

class NotificationSettingsError(RuntimeError):
    """A notification appearance setting could not be applied safely."""

def default_preferences() -> dict[str, object]:
    return {"schema":SCHEMA,"corner_radius":14,"border_width":1,"padding":12,
            "font_size":13,"spacing":8,"background_opacity":0.90}

def normalize_preferences(value: object) -> dict[str, object]:
    if not isinstance(value,dict) or value.get("schema")!=SCHEMA:
        raise NotificationSettingsError("Saved notification preferences use an unsupported schema.")
    payload={key:item for key,item in value.items() if key!="schema"}
    if set(payload)!=FIELDS:
        raise NotificationSettingsError("Notification preferences contain missing or unknown fields.")
    result=default_preferences(); result.update(payload)
    for name,minimum,maximum in (
        ("corner_radius",0,24),("border_width",0,4),("padding",4,24),
        ("font_size",10,18),("spacing",0,16),
    ):
        number=result[name]
        if isinstance(number,bool) or not isinstance(number,int) or not minimum<=number<=maximum:
            raise NotificationSettingsError(f"{name.replace('_',' ').title()} must be an integer between {minimum} and {maximum}.")
    opacity=result["background_opacity"]
    if isinstance(opacity,bool) or not isinstance(opacity,(int,float)) or not 0.70<=float(opacity)<=1.00:
        raise NotificationSettingsError("Background opacity must be between 0.70 and 1.00.")
    opacity=float(opacity); steps=round((opacity-.70)/.05)
    if abs(opacity-(.70+steps*.05))>1e-7:
        raise NotificationSettingsError("Background opacity must use 0.05 increments.")
    result["background_opacity"]=round(opacity,2)
    return result

def _preferences_path() -> Path:
    home=Path.home().resolve(strict=True)
    config=Path(os.environ.get("XDG_CONFIG_HOME",home/".config"))
    if not config.is_absolute(): raise NotificationSettingsError("XDG_CONFIG_HOME must be absolute.")
    path=Path(os.path.abspath(config)); protected=Path("/mnt/storage")
    if path==protected or protected in path.parents: raise NotificationSettingsError("The protected /mnt/storage path is unavailable.")
    if path==home or home not in path.parents: raise NotificationSettingsError("Notification settings must remain inside the user's home.")
    current=home
    for part in path.relative_to(home).parts:
        current=current/part
        if current.is_symlink(): raise NotificationSettingsError("A symlink in notification settings is not allowed.")
    return path/"arch-hyprland-desktop"/"notifications.json"

def _read_preferences_bytes() -> bytes | None:
    path=_preferences_path()
    try: info=path.lstat()
    except FileNotFoundError: return None
    except OSError as exc: raise NotificationSettingsError("Could not inspect notification preferences.") from exc
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or info.st_size>32768:
        raise NotificationSettingsError("Notification preferences must be a small regular file.")
    try: return path.read_bytes()
    except OSError as exc: raise NotificationSettingsError("Could not read notification preferences.") from exc

def load_preferences() -> dict[str, object]:
    raw=_read_preferences_bytes()
    if raw is None: return default_preferences()
    try: value=json.loads(raw.decode("utf-8"))
    except (UnicodeError,json.JSONDecodeError) as exc: raise NotificationSettingsError("Saved notification preferences are invalid.") from exc
    return normalize_preferences(value)

def _atomic_write(path: Path,data: bytes,mode: int=0o600) -> None:
    try: appearance._atomic_write(path,data,mode)
    except appearance.AppearanceError as exc: raise NotificationSettingsError(str(exc)) from exc

def _current_palette() -> dict[str, object]:
    try:
        mode=appearance.get_effective_palette_mode()
        palette=appearance._load_wallpaper_palette(mode)
        if palette is not None: return palette
        return appearance._wallpaper_palette_for_mode({"schema":1,"source":"no-active-wallpaper","fallback_used":True},mode)
    except appearance.AppearanceError as exc:
        raise NotificationSettingsError(str(exc)) from exc

def _rgba(value: object,opacity: float) -> str:
    if not isinstance(value,str) or not re.fullmatch(r"#[0-9a-fA-F]{6}",value):
        raise NotificationSettingsError("The active wallpaper palette contains an invalid color.")
    red,green,blue=(int(value[i:i+2],16) for i in (1,3,5))
    return f"rgba({red}, {green}, {blue}, {opacity:.2f})"

def _resolved_palette(palette: object | None) -> dict[str,object]:
    selected=palette if palette is not None else _current_palette()
    if not isinstance(selected,dict): raise NotificationSettingsError("The wallpaper palette is invalid.")
    try: return appearance._wallpaper_palette_for_mode(selected,str(selected.get("mode","dark")))
    except appearance.AppearanceError as exc: raise NotificationSettingsError(str(exc)) from exc

def render_css(value: object,palette: object | None=None) -> str:
    p=normalize_preferences(value); c=_resolved_palette(palette)
    radius=p["corner_radius"]; border=p["border_width"]; padding=p["padding"]
    font=p["font_size"]; spacing=p["spacing"]; opacity=p["background_opacity"]
    surface=_rgba(c["surface_tint"],opacity); card=_rgba(c["surface_tint"],min(1.0,opacity+.04))
    accent=str(c["accent"]); border_color=str(c["border"]); foreground=str(c["foreground"])
    accent_foreground=str(c["accent_foreground"])
    return (
        "/* Generated by Arch Hyprland Settings. Managed SwayNC visual preferences. */\n"
        f".control-center {{ background-color: {surface}; border: {border}px solid {border_color}; border-radius: {radius}px; padding: {padding}px; }}\n"
        f".notification-row {{ margin: {spacing}px; }}\n"
        f".notification {{ background-color: {card}; border: {border}px solid {border_color}; border-radius: {radius}px; padding: {padding}px; color: {foreground}; font-size: {font}px; }}\n"
        f".notification-title {{ color: {foreground}; font-size: {font}px; font-weight: 700; }}\n"
        f".notification-body {{ color: {foreground}; font-size: {font}px; }}\n"
        f".notification-action, .control-center button {{ border-radius: {max(0,radius-4)}px; padding: {max(4,padding-4)}px; border-color: {accent}; }}\n"
        f".notification-action:hover, .control-center button:hover {{ background-color: {accent}; color: {accent_foreground}; }}\n"
    )

def render_preview_css(value: object,palette: object | None=None) -> str:
    p=normalize_preferences(value); c=_resolved_palette(palette)
    radius=p["corner_radius"]; border=p["border_width"]; padding=p["padding"]; font=p["font_size"]
    opacity=p["background_opacity"]; background=_rgba(c["surface_tint"],opacity)
    card=_rgba(c["surface_tint"],min(1.0,opacity+.04))
    return (
        f".notification-preview-center {{ background: {background}; border: {border}px solid {c['border']}; border-radius: {radius}px; padding: {padding}px; }}"
        f".notification-preview-card {{ background: {card}; border: {border}px solid {c['border']}; border-radius: {radius}px; padding: {padding}px; }}"
        f".notification-preview-title {{ color: {c['foreground']}; font-size: {font}px; font-weight: 700; }}"
        f".notification-preview-body {{ color: {c['foreground']}; font-size: {font}px; }}"
        f".notification-preview-action {{ background: {c['accent']}; color: {c['accent_foreground']}; border-radius: {max(0,radius-4)}px; padding: 4px 10px; }}"
    )

def apply_settings(value: object) -> dict[str,object]:
    if os.geteuid()==0: raise NotificationSettingsError("Run Settings as the normal desktop user, never as root.")
    preferences=normalize_preferences(value); palette=_current_palette(); css=render_css(preferences,palette)
    style_path=appearance._user_files()["swaync"]; state_path=appearance._state_file(); pref_path=_preferences_path()
    try:
        keys=appearance._schema_keys()
        state=appearance._ensure_state(keys,subprocess.run)
        style_before=appearance._capture_user_file(style_path)
        state_before_file=appearance._capture_user_file(state_path)
        prefs_before=_read_preferences_bytes()
        state_before=json.loads(json.dumps(state))
    except (appearance.AppearanceError,OSError,NotificationSettingsError,json.JSONDecodeError) as exc:
        raise NotificationSettingsError(f"Could not prepare SwayNC styling: {exc}") from exc
    try:
        appearance._managed_css(style_path,"swaync",css,state)
        appearance._atomic_write(state_path,(json.dumps(state,indent=2,sort_keys=True)+"\n").encode("utf-8"))
        stored={"schema":SCHEMA,**preferences}
        _atomic_write(pref_path,(json.dumps(stored,indent=2,sort_keys=True)+"\n").encode("utf-8"))
        reloaded=appearance._reload_swaync()
    except Exception as exc:
        rollback_errors=[]
        try: appearance._restore_captured_file(style_path,style_before)
        except Exception as err: rollback_errors.append(str(err))
        try: appearance._restore_captured_file(state_path,state_before_file)
        except Exception as err: rollback_errors.append(str(err))
        pref_snapshot={
            "exists":prefs_before is not None,
            "content":__import__("base64").b64encode(prefs_before or b"").decode("ascii"),
            "mode":0o600,
            "last_written_sha256":"",
        }
        try: appearance._restore_captured_file(pref_path,pref_snapshot)
        except Exception as err: rollback_errors.append(str(err))
        state.clear(); state.update(state_before)
        suffix=f" Rollback issues: {'; '.join(rollback_errors)}" if rollback_errors else ""
        raise NotificationSettingsError(f"SwayNC styles were not applied: {exc}.{suffix}") from exc
    return {"preferences":preferences,"style_path":str(style_path),"reloaded":reloaded,"palette_mode":palette["mode"]}

def main(argv: list[str] | None=None) -> int:
    import argparse
    parser=argparse.ArgumentParser(description="Apply bounded SwayNC visual settings.")
    parser.add_argument("--status",action="store_true")
    args=parser.parse_args(argv)
    try:
        if args.status:
            print(json.dumps(load_preferences(),indent=2,sort_keys=True)); return 0
        result=apply_settings(load_preferences())
        print("SwayNC styling applied." if result["reloaded"] else "SwayNC styling saved; reload when SwayNC starts.")
        return 0
    except NotificationSettingsError as exc:
        print(f"Notifications: {exc}",file=sys.stderr); return 1

if __name__=="__main__": raise SystemExit(main())
