"""Read-only project, Arch and Flathub update checks for Settings."""
from __future__ import annotations
from datetime import datetime, timezone
import json, os, re, shutil, stat, subprocess
from pathlib import Path
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

GITHUB_RELEASE_API="https://api.github.com/repos/sunxsaturn/Ouroboros/releases?per_page=20"
GITHUB_RELEASES_PAGE="https://github.com/sunxsaturn/Ouroboros/releases"
MAX_OUTPUT_BYTES=128*1024
MAX_ITEMS=100
UPDATE_PREFS_SCHEMA=1


class UpdateCheckError(RuntimeError):
    """A read-only update check could not be completed safely."""

AUTO_UPDATE_SYSTEM_REPORT = Path("/var/lib/ouroboros/automatic-updates/latest-system.json")
MAX_AUTO_UPDATE_REPORT_BYTES = 64 * 1024


def _read_auto_update_report(
    path: Path,
    expected_uid: int,
    expected_scope: str,
) -> dict[str, object] | None:
    """Read one bounded, private update report without following path symlinks."""
    current = Path(path.anchor)
    for part in path.parts[1:-1]:
        current = current / part
        try:
            if current.is_symlink():
                raise UpdateCheckError("A symlink in an automatic-update report path is refused.")
        except OSError as exc:
            raise UpdateCheckError("Could not inspect an automatic-update report path.") from exc

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise UpdateCheckError("Could not safely open the automatic-update report.") from exc
    try:
        info = os.fstat(descriptor)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != expected_uid
            or info.st_mode & 0o022
            or info.st_size <= 0
            or info.st_size > MAX_AUTO_UPDATE_REPORT_BYTES
        ):
            raise UpdateCheckError("The automatic-update report has unsafe ownership, permissions or size.")
        data = bytearray()
        while len(data) <= MAX_AUTO_UPDATE_REPORT_BYTES:
            chunk = os.read(descriptor, min(8192, MAX_AUTO_UPDATE_REPORT_BYTES + 1 - len(data)))
            if not chunk:
                break
            data.extend(chunk)
        if len(data) > MAX_AUTO_UPDATE_REPORT_BYTES:
            raise UpdateCheckError("The automatic-update report exceeds the size limit.")
    finally:
        os.close(descriptor)

    try:
        value = json.loads(data.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise UpdateCheckError("The automatic-update report contains invalid JSON.") from exc
    if (
        not isinstance(value, dict)
        or value.get("schema") != 1
        or value.get("scope") != expected_scope
        or value.get("status") not in {"completed", "no_updates", "partial", "failed"}
        or not isinstance(value.get("completed_at"), str)
        or not isinstance(value.get("results"), dict)
        or value.get("reboot_required") is not False
    ):
        raise UpdateCheckError("The automatic-update report has an unsupported format.")
    return value


def read_auto_update_history(home: Path | None = None) -> dict[str, dict[str, object] | None]:
    """Read the last scheduled system and user update reports without writing."""
    system = _read_auto_update_report(
        AUTO_UPDATE_SYSTEM_REPORT,
        0,
        "system",
    )
    try:
        current_home = (Path(home) if home is not None else Path.home()).resolve(strict=True)
    except OSError as exc:
        raise UpdateCheckError("The desktop user's home directory is unavailable.") from exc

    state_value = os.environ.get("XDG_STATE_HOME")
    state_home = Path(state_value) if state_value else current_home / ".local" / "state"
    if not state_home.is_absolute():
        raise UpdateCheckError("XDG_STATE_HOME must be absolute.")
    state_home = Path(os.path.abspath(state_home))
    if state_home == current_home or current_home not in state_home.parents:
        raise UpdateCheckError("User automatic-update reports must remain inside the home directory.")

    current = current_home
    for part in state_home.relative_to(current_home).parts:
        current = current / part
        try:
            if current.is_symlink():
                raise UpdateCheckError("A symlink in the user update-report path is refused.")
        except OSError as exc:
            raise UpdateCheckError("Could not inspect the user update-report path.") from exc

    user = _read_auto_update_report(
        state_home / "ouroboros" / "automatic-updates" / "latest-user.json",
        os.getuid(),
        "user",
    )
    return {"system": system, "user": user}


def _version_parts(value: str):
    """Parse SemVer including multi-part prerelease identifiers such as alpha.110.5."""
    if not isinstance(value, str):
        return None
    pattern = (
        r"v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
        r"(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
        r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
    )
    match = re.fullmatch(pattern, value.strip())
    if not match:
        return None
    major, minor, patch, prerelease = match.groups()
    if prerelease is None:
        return (int(major), int(minor), int(patch), 1, ())
    identifiers = []
    for identifier in prerelease.split("."):
        if identifier.isdigit():
            if len(identifier) > 1 and identifier.startswith("0"):
                return None
            identifiers.append((0, int(identifier)))
        else:
            identifiers.append((1, identifier))
    return (int(major), int(minor), int(patch), 0, tuple(identifiers))

def compare_versions(current: str,latest: str):
    left=_version_parts(current); right=_version_parts(latest)
    if left is None or right is None: return None
    return (right>left)-(right<left)

def _read_local_version(project_root: Path):
    path=project_root/"VERSION"
    try:
        info=path.lstat()
        if path.is_symlink() or not path.is_file() or info.st_size>128:
            raise UpdateCheckError("The local VERSION file is not a small regular file.")
        value=path.read_text(encoding="utf-8").strip()
    except OSError as exc: raise UpdateCheckError("Could not read the local project VERSION file.") from exc
    if _version_parts(value) is None: raise UpdateCheckError("The local project VERSION value is unsupported.")
    return value

def check_project_release(project_root: Path,opener: Callable=urlopen,timeout: int=8):
    current=_read_local_version(project_root)
    request=Request(GITHUB_RELEASE_API,headers={"Accept":"application/vnd.github+json","User-Agent":"Ouroboros-Updates"},method="GET")
    try:
        with opener(request,timeout=timeout) as response: raw=response.read(256*1024+1)
    except HTTPError as exc:
        if exc.code==404:
            return {"status":"no_release","current_version":current,"message":"No published GitHub release was found yet.","url":GITHUB_RELEASES_PAGE,"items":[]}
        return {"status":"error","current_version":current,"message":f"GitHub release check returned HTTP {exc.code}.","url":GITHUB_RELEASES_PAGE,"items":[]}
    except (URLError,TimeoutError,OSError) as exc:
        return {"status":"unavailable","current_version":current,"message":f"GitHub release check could not connect: {type(exc).__name__}.","url":GITHUB_RELEASES_PAGE,"items":[]}
    if len(raw)>256*1024:
        return {"status":"error","current_version":current,"message":"GitHub release response exceeded the size limit.","url":GITHUB_RELEASES_PAGE,"items":[]}
    try: release=json.loads(raw.decode("utf-8"))
    except (UnicodeError,json.JSONDecodeError):
        return {"status":"error","current_version":current,"message":"GitHub returned an invalid release response.","url":GITHUB_RELEASES_PAGE,"items":[]}
    if not isinstance(release,list):
        return {"status":"error","current_version":current,"message":"GitHub returned an unexpected release list.","url":GITHUB_RELEASES_PAGE,"items":[]}
    published=[item for item in release if isinstance(item,dict) and not item.get("draft")]
    if not published:
        return {"status":"no_release","current_version":current,"message":"No published GitHub release was found yet.","url":GITHUB_RELEASES_PAGE,"items":[]}
    versioned = [
        (_version_parts(item.get("tag_name", "")), item)
        for item in published
        if isinstance(item.get("tag_name"), str)
    ]
    versioned = [(version, item) for version, item in versioned if version is not None]
    if not versioned:
        return {"status":"unavailable","current_version":current,"message":"No published release has a supported project version.","url":GITHUB_RELEASES_PAGE,"items":[]}
    _latest_parts, release = max(versioned, key=lambda pair: pair[0])
    tag=release["tag_name"]
    comparison=compare_versions(current,tag)
    url=release.get("html_url")
    if not isinstance(url,str) or not url.startswith("https://github.com/"): url=GITHUB_RELEASES_PAGE
    name=release.get("name"); notes=release.get("body")
    return {
        "status":"update_available" if comparison==1 else "up_to_date" if comparison in (0,-1) else "unavailable",
        "current_version":current,"latest_version":tag,
        "release_name":str(name)[:160] if isinstance(name,str) else tag,
        "release_notes":str(notes)[:1200] if isinstance(notes,str) else "",
        "message":f"Version {tag} is available." if comparison==1 else f"Installed version {current} is current." if comparison==0 else f"Installed version {current} is newer than published release {tag}." if comparison==-1 else "Could not compare project versions.",
        "url":url,"items":[]
    }

def _run_read_only(argv: list[str],runner: Callable=subprocess.run,timeout: int=30):
    executable=shutil.which(argv[0],path="/usr/bin:/bin")
    if not executable: return None,"",f"{argv[0]} is not installed."
    env={"PATH":"/usr/bin:/bin","LANG":"C.UTF-8"}
    for key in ("HOME","XDG_CONFIG_HOME","XDG_STATE_HOME","XDG_RUNTIME_DIR","DBUS_SESSION_BUS_ADDRESS"):
        if key in os.environ: env[key]=os.environ[key]
    try:
        result=runner([executable,*argv[1:]],stdin=subprocess.DEVNULL,capture_output=True,text=True,
                      encoding="utf-8",errors="replace",timeout=timeout,check=False,shell=False,env=env)
    except subprocess.TimeoutExpired: return None,"",f"{argv[0]} timed out."
    except OSError as exc: return None,"",f"{argv[0]} could not run: {type(exc).__name__}."
    output=(result.stdout or "")[:MAX_OUTPUT_BYTES]
    if len(result.stdout or "")>MAX_OUTPUT_BYTES: return None,"",f"{argv[0]} output exceeded the safety limit."
    return int(result.returncode),output,None

def check_arch_updates(runner: Callable=subprocess.run):
    # checkupdates uses a separate temporary DB; never fall back to pacman -Sy.
    code,output,error=_run_read_only(["checkupdates","--nocolor"],runner)
    if error: return {"status":"unavailable" if "not installed" in error else "error","message":error if "not installed" in error else "Arch package check failed.","items":[]}
    if code==2: return {"status":"none","message":"No Arch package updates are available.","items":[]}
    if code!=0: return {"status":"error","message":"checkupdates did not complete successfully.","items":[]}
    items=[]
    for line in output.splitlines():
        parts=line.split()
        if not parts: continue
        name=parts[0]
        if not re.fullmatch(r"[A-Za-z0-9@_.+-]{1,128}",name): continue
        items.append({"name":name,"versions":" ".join(parts[1:])[:180]})
        if len(items)>=MAX_ITEMS: break
    return {"status":"updates" if items else "none","message":f"{len(items)} Arch package update(s) available." if items else "No Arch package updates are available.","items":items}

def check_flatpak_updates(runner: Callable=subprocess.run):
    """Check both per-user and system Flatpak installations independently."""
    items = []
    errors = []
    available = 0
    for scope, installation in (("--user", "user"), ("--system", "system")):
        code, output, error = _run_read_only(
            ["flatpak", scope, "remote-ls", "--updates",
             "--columns=application,version,origin"],
            runner,
        )
        if error:
            if "not installed" in error:
                return {"status": "unavailable", "message": error, "items": []}
            errors.append(f"{installation}: {error}")
            continue
        if code != 0:
            errors.append(f"{installation}: Flatpak update check failed (exit {code}).")
            continue
        available += 1
        for line in output.splitlines():
            if not line.strip():
                continue
            columns = [part.strip() for part in line.split("\t")]
            if len(columns) < 2:
                columns = line.split(None, 2)
            if not columns:
                continue
            app_id = columns[0][:160]
            if not re.fullmatch(r"[A-Za-z0-9_.+-]{2,160}", app_id):
                continue
            items.append({
                "name": app_id,
                "application": app_id,
                "version": columns[1][:80] if len(columns) > 1 else "",
                "origin": columns[2][:80] if len(columns) > 2 else "",
                "installation": installation,
            })
            if len(items) >= MAX_ITEMS:
                break
        if len(items) >= MAX_ITEMS:
            break
    if items:
        suffix = f" Some checks failed: {'; '.join(errors)}" if errors else ""
        return {
            "status": "updates",
            "message": f"{len(items)} Flatpak application update(s) available across user/system installations.{suffix}",
            "items": items,
        }
    if errors and available == 0:
        return {"status": "error", "message": "; ".join(errors), "items": []}
    if errors:
        return {"status": "partial", "message": "; ".join(errors), "items": []}
    return {"status": "none", "message": "No Flatpak application updates are available.", "items": []}

def check_updates(project_root: Path,runner: Callable=subprocess.run,opener: Callable=urlopen):
    report={"checked_at":datetime.now(timezone.utc).isoformat(timespec="seconds"),"read_only":True,"apply_supported":False,"project":{},"arch":{},"flatpak":{}}
    try: report["project"]=check_project_release(project_root,opener=opener)
    except UpdateCheckError as exc: report["project"]={"status":"error","message":str(exc),"items":[]}
    report["arch"]=check_arch_updates(runner)
    report["flatpak"]=check_flatpak_updates(runner)
    return report

def main(argv=None):
    import argparse
    parser=argparse.ArgumentParser(description="Read-only project, Arch and Flathub update checks.")
    parser.add_argument("--json",action="store_true")
    parser.add_argument("--indicator",action="store_true",help="print a compact icon-only Waybar update indicator")
    args=parser.parse_args(argv)
    report=check_updates(Path(__file__).resolve().parents[2])
    if args.indicator:
        sources = (report["project"], report["arch"], report["flatpak"])
        pending = any(item.get("status") in {"update_available", "updates"} for item in sources)
        errors = [item.get("message", "check unavailable") for item in sources
                  if item.get("status") in {"unavailable", "error", "partial"}]
        if pending:
            icon, state = "↑", "updates-available"
            detail = "Updates are available."
        elif errors:
            icon, state = "!", "updates-warning"
            detail = "Some update sources could not be checked: " + " ".join(errors)
        else:
            icon, state = "↻", "updates-current"
            detail = "No updates are currently reported."
        print(json.dumps({"text": icon, "tooltip": detail, "class": state}, ensure_ascii=False))
    elif args.json: print(json.dumps(report,indent=2,sort_keys=True))
    else:
        print(f"Checked at: {report['checked_at']}")
        for key in ("project","arch","flatpak"):
            source=report[key]; print(f"{key.title()}: {source.get('message',source.get('status','unknown'))}")
            for item in source.get("items",[]): print(f"  - {item}")
        print("Read-only check only. No package, Flatpak or project changes were made.")
    return 0
if __name__=="__main__": raise SystemExit(main())
