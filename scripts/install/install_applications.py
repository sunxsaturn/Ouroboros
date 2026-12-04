#!/usr/bin/env python3
"""Install official Arch applications first, using Flathub only as fallback."""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "manifests" / "applications.toml"
FLATHUB_URL = "https://dl.flathub.org/repo/flathub.flatpakrepo"
FLATHUB_REPO_URL = "https://dl.flathub.org/repo/"
PACKAGE_RE = re.compile(r"^[a-z0-9][a-z0-9@._+:-]*$")
APP_ID_RE = re.compile(r"^[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+$")
BRANCH_RE = re.compile(r"^[A-Za-z0-9._-]+$")
OFFICIAL_REPOSITORIES = {"core", "extra", "multilib"}


def load_manifest(path: Path = MANIFEST) -> dict[str, Any]:
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ValueError(f"cannot read application manifest: {exc}") from exc
    if set(data) != {"workstation", "packages"}:
        raise ValueError("application manifest must define only one fixed workstation set and its packages")
    workstation, packages = data.get("workstation"), data.get("packages")
    if not isinstance(workstation, dict) or set(workstation) != {"packages"}:
        raise ValueError("application manifest must define one fixed workstation set")
    if not isinstance(packages, dict) or not packages:
        raise ValueError("application manifest must define packages")
    entries = workstation.get("packages")
    if not isinstance(entries, list) or not entries:
        raise ValueError("the fixed workstation set must contain a non-empty package list")
    if any(not isinstance(name, str) for name in entries):
        raise ValueError("the fixed workstation set contains an invalid application reference")
    if len(entries) != len(set(entries)):
        raise ValueError("the fixed workstation set contains duplicate applications")
    for name, record in packages.items():
        if not isinstance(name, str) or not PACKAGE_RE.fullmatch(name) or not isinstance(record, dict):
            raise ValueError(f"invalid application record: {name!r}")
        source = record.get("source")
        if source == "official":
            package_name = record.get("package")
            repository = record.get("repository")
            if set(record) != {"source", "package", "repository"}:
                raise ValueError(f"{name}: native records require only source, package and repository fields")
            if not isinstance(package_name, str) or not PACKAGE_RE.fullmatch(package_name):
                raise ValueError(f"{name}: a valid official Arch package name is required")
            if repository not in OFFICIAL_REPOSITORIES:
                raise ValueError(f"{name}: repository must be one of {', '.join(sorted(OFFICIAL_REPOSITORIES))}")
        elif source == "flatpak":
            app_id = record.get("app_id")
            if set(record) not in ({"source", "app_id"}, {"source", "app_id", "branch"}):
                raise ValueError(f"{name}: Flatpak records require app_id and do not accept native fields")
            if not isinstance(app_id, str) or not APP_ID_RE.fullmatch(app_id):
                raise ValueError(f"{name}: a valid Flatpak app_id is required")
            if "branch" in record and (
                not isinstance(record["branch"], str)
                or not BRANCH_RE.fullmatch(record["branch"])
            ):
                raise ValueError(f"{name}: invalid Flatpak branch")
        else:
            raise ValueError(f"{name}: source must be official or flatpak; AUR is forbidden")
    unknown = set(entries) - set(packages)
    unselected = set(packages) - set(entries)
    if unknown:
        raise ValueError("fixed workstation set references an unknown application")
    if unselected:
        raise ValueError("every declared application must belong to the fixed workstation set")
    return data


def resolve_applications(data: dict[str, Any]) -> list[dict[str, str]]:
    """Return every application in the sole fixed workstation set, in manifest order."""
    names = data["workstation"]["packages"]
    packages = data["packages"]
    return [{"name": name, **packages[name]} for name in names]


def run_output(command: list[str], timeout: int = 10) -> subprocess.CompletedProcess:
    return subprocess.run(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
        shell=False,
        env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": str(Path.home())},
    )


def run_check(command: list[str]) -> bool:
    try:
        return run_output(command).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def configured_pacman_repositories() -> tuple[set[str], str | None]:
    if not shutil.which("pacman-conf", path="/usr/bin:/bin"):
        return set(), "pacman-conf is required to verify configured package repositories"
    try:
        result = run_output(["pacman-conf", "--repo-list"])
    except (OSError, subprocess.SubprocessError):
        return set(), "configured Pacman repositories could not be inspected"
    if result.returncode != 0:
        return set(), "configured Pacman repositories could not be inspected"
    repositories = {line.strip() for line in result.stdout.splitlines() if line.strip()}
    if not repositories:
        return set(), "no Pacman repositories are configured"
    # Testing repositories are disabled by the base install apply phase.
    # Ignore them during read-only preflight so the initial plan can proceed.
    repositories = {name for name in repositories if name != "testing" and not name.endswith("-testing")}
    unapproved = sorted(repositories - OFFICIAL_REPOSITORIES)
    if unapproved:
        return repositories, "unapproved Pacman repositories are enabled: " + ", ".join(unapproved)
    return repositories, None


def foreign_package_names() -> tuple[set[str], str | None]:
    """Return packages absent from every configured sync database.

    Pacman returns status 1 with empty output for a valid empty result on the
    supported host; any other nonzero result is treated as an inspection error.
    """
    try:
        result = run_output(["pacman", "-Qm"], timeout=15)
    except (OSError, subprocess.SubprocessError):
        return set(), "foreign package provenance could not be inspected"
    if result.returncode == 1 and not result.stdout.strip() and not result.stderr.strip():
        return set(), None
    if result.returncode != 0:
        return set(), "foreign package provenance could not be inspected"
    names: set[str] = set()
    for line in result.stdout.splitlines():
        fields = line.split()
        if not fields or not PACKAGE_RE.fullmatch(fields[0]):
            return set(), "foreign package query returned an invalid result"
        names.add(fields[0])
    return names, None


def flatpak_system_remotes() -> tuple[dict[str, str], str | None]:
    """Inspect system-wide remotes and reject anything except official Flathub."""
    if not shutil.which("flatpak", path="/usr/bin:/bin"):
        return {}, None
    try:
        result = run_output(["flatpak", "remotes", "--system", "--show-disabled", "--columns=name,url"])
    except (OSError, subprocess.SubprocessError):
        return {}, "system Flatpak remotes could not be inspected"
    if result.returncode != 0:
        return {}, "system Flatpak remotes could not be inspected"
    remotes: dict[str, str] = {}
    for line in result.stdout.splitlines():
        fields = line.split()
        if not fields:
            continue
        if len(fields) < 2 or fields[0] in remotes:
            return {}, "system Flatpak remote listing was malformed"
        remotes[fields[0]] = fields[1].rstrip("/")
    unapproved = sorted(set(remotes) - {"flathub"})
    if unapproved:
        return remotes, "unapproved system Flatpak remotes are enabled: " + ", ".join(unapproved)
    if "flathub" in remotes and remotes["flathub"] != FLATHUB_REPO_URL.rstrip("/"):
        return remotes, "the system flathub remote does not point to the official Flathub repository"
    return remotes, None


def flatpak_app_origin(ref: str) -> tuple[str | None, str | None]:
    try:
        result = run_output(["flatpak", "info", "--system", "--show-origin", ref])
    except (OSError, subprocess.SubprocessError):
        return None, "installed Flatpak application origin could not be inspected"
    if result.returncode != 0:
        return None, None
    origin = result.stdout.strip()
    if not origin or "\n" in origin:
        return None, "installed Flatpak application origin was invalid"
    return origin, None


def flatpak_remote_configured() -> bool:
    remotes, error = flatpak_system_remotes()
    return error is None and remotes.get("flathub") == FLATHUB_REPO_URL.rstrip("/")


def flatpak_ref(package: dict[str, str]) -> str:
    suffix = f"//{package['branch']}" if package.get("branch") else ""
    return package["app_id"] + suffix


def preflight(selected: list[dict[str, str]], flatpak_will_be_installed: bool = False):
    native_pending: list[dict[str, str]] = []
    flatpak_pending: list[dict[str, str]] = []
    blockers: list[str] = []
    native = [p for p in selected if p["source"] == "official"]
    flatpak = [p for p in selected if p["source"] == "flatpak"]
    pacman_available = bool(shutil.which("pacman", path="/usr/bin:/bin"))
    repositories: set[str] = set()
    foreign: set[str] = set()
    source_inspection_error: str | None = None

    if native or flatpak:
        if not pacman_available:
            blockers.append("pacman is required to verify official Arch package sources")
        else:
            repositories, repo_error = configured_pacman_repositories()
            if repo_error:
                blockers.append(repo_error)
            foreign, foreign_error = foreign_package_names()
            if foreign_error:
                blockers.append(foreign_error)
            source_inspection_error = repo_error or foreign_error

    if native and pacman_available and source_inspection_error is None:
        for package in native:
            name = package["package"]
            repository = package["repository"]
            qualified = f"{repository}/{name}"
            if repository not in repositories:
                if repository == "multilib":
                    blockers.append(f"{qualified} is unavailable; enable the official [multilib] repository in /etc/pacman.conf")
                else:
                    blockers.append(f"required official repository is not enabled: {repository}")
                continue
            if not run_check(["pacman", "-Si", qualified]):
                blockers.append(f"not available in the official {repository} repository: {name}")
                continue
            if run_check(["pacman", "-Q", name]):
                if name in foreign:
                    blockers.append(f"{name} is installed as a foreign package, not from an approved synchronized repository")
                continue
            native_pending.append(package)

    if flatpak:
        flatpak_installed = bool(shutil.which("flatpak", path="/usr/bin:/bin"))
        flatpak_available = flatpak_installed
        if pacman_available and source_inspection_error is None:
            if "extra" not in repositories:
                blockers.append("the official [extra] repository must be enabled for Flatpak")
            elif not run_check(["pacman", "-Si", "extra/flatpak"]):
                blockers.append("extra/flatpak is unavailable in the official [extra] repository")
            elif not flatpak_installed and flatpak_will_be_installed:
                flatpak_available = True
                print("Flatpak will be installed from the official Arch repositories before fallback applications.")
            if flatpak_installed:
                if not run_check(["pacman", "-Q", "flatpak"]):
                    blockers.append("the flatpak executable is not backed by the installed official Arch flatpak package")
                elif "flatpak" in foreign:
                    blockers.append("Flatpak is installed as a foreign package, not from an approved synchronized repository")
        if not flatpak_available:
            blockers.append("Flatpak is required for fallback applications; it must come from official Arch repositories")
        else:
            remotes, remote_error = flatpak_system_remotes()
            if remote_error:
                blockers.append(remote_error)
            remote_ready = remote_error is None and remotes.get("flathub") == FLATHUB_REPO_URL.rstrip("/")
            for package in flatpak:
                ref = flatpak_ref(package)
                if run_check(["flatpak", "info", "--system", ref]):
                    origin, origin_error = flatpak_app_origin(ref)
                    if origin_error:
                        blockers.append(origin_error)
                    elif origin != "flathub":
                        blockers.append(f"{ref} is installed from an unapproved Flatpak origin")
                    continue
                if remote_ready and not run_check(["flatpak", "remote-info", "--system", "flathub", ref]):
                    blockers.append(f"Flathub application or branch is unavailable: {ref}")
                flatpak_pending.append(package)
    return native_pending, flatpak_pending, blockers


def install_official_apps(packages: list[dict[str, str]]) -> int:
    targets = [f"{p['repository']}/{p['package']}" for p in packages]
    if not targets:
        return 0
    # Explicit official repository-qualified pacman targets only: no helper or AUR.
    return subprocess.run(
        ["sudo", "pacman", "-S", "--needed", "--noconfirm", *targets], check=False
    ).returncode


def prepare_flatpak_apps(packages: list[dict[str, str]]) -> int:
    """Prepare and validate every fallback before native app installation."""
    if not packages:
        return 0
    if not shutil.which("flatpak", path="/usr/bin:/bin"):
        result = subprocess.run(
            ["sudo", "pacman", "-S", "--needed", "--noconfirm", "extra/flatpak"], check=False
        )
        if result.returncode:
            return result.returncode
    remotes, remote_error = flatpak_system_remotes()
    if remote_error:
        print(f"BLOCKED — {remote_error}.", file=sys.stderr)
        return 4
    if "flathub" not in remotes:
        result = subprocess.run(
            ["sudo", "flatpak", "remote-add", "--system", "--if-not-exists",
             "flathub", FLATHUB_URL], check=False
        )
        if result.returncode:
            return result.returncode
    for package in packages:
        ref = flatpak_ref(package)
        if run_check(["flatpak", "info", "--system", ref]):
            origin, origin_error = flatpak_app_origin(ref)
            if origin_error or origin != "flathub":
                print(f"BLOCKED — installed application has an unapproved Flathub origin: {ref}", file=sys.stderr)
                return 4
            continue
        if not run_check(["flatpak", "remote-info", "--system", "flathub", ref]):
            print(f"BLOCKED — Flathub application or branch unavailable: {ref}", file=sys.stderr)
            return 4
    return 0


def install_flatpak_apps(packages: list[dict[str, str]]) -> int:
    refs = [flatpak_ref(p) for p in packages
            if not run_check(["flatpak", "info", "--system", flatpak_ref(p)])]
    if not refs:
        return 0
    return subprocess.run(
        ["sudo", "flatpak", "install", "--system", "--noninteractive",
         "--assumeyes", "flathub", *refs], check=False
    ).returncode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="show the plan without changing the system (default)")
    mode.add_argument("--apply", action="store_true", help="install the complete workstation application set")
    mode.add_argument("--verify", action="store_true", help="fail unless every fixed workstation application is installed from its approved source")
    parser.add_argument("--flatpak-will-be-installed", action="store_true", help="allow clean-install preflight before base setup installs Flatpak")
    parser.add_argument("--yes", action="store_true", help="skip helper confirmation after unified installer confirmation")
    args = parser.parse_args()

    if os.geteuid() == 0:
        print("Refusing: run this helper as the normal desktop user, not root.", file=sys.stderr)
        return 3
    if args.apply:
        if not Path("/etc/os-release").is_file() or "ID=arch" not in Path("/etc/os-release").read_text(encoding="utf-8"):
            print("Refusing: application installation is supported on Arch Linux only.", file=sys.stderr)
            return 3

    try:
        data = load_manifest()
        selected = resolve_applications(data)
    except ValueError as exc:
        print(f"APPLICATION VALIDATION FAILED: {exc}", file=sys.stderr)
        return 2

    native_pending, flatpak_pending, blockers = preflight(selected, args.flatpak_will_be_installed)
    print("Application set: complete workstation (fixed).")
    print("PLAN ONLY — no package, repository, or configuration changes will be made." if not args.apply else "Preflight complete; preparing the approved application transaction.")
    if selected:
        print("Complete workstation applications (official native first; Flatpak fallbacks):")
        for package in selected:
            pending = native_pending if package["source"] == "official" else flatpak_pending
            detail = f"{package['repository']}/{package['package']}" if package["source"] == "official" else flatpak_ref(package)
            state = "already installed" if package not in pending else "planned"
            print(f"  {package['name']:24} {detail} [{package['source']}] ({state})")
    else:
        print("The fixed workstation application set is empty.")
    if blockers:
        print("BLOCKED — resolve these items before any changes:")
        for blocker in blockers:
            print(f"  - {blocker}")
        return 4
    if args.verify:
        missing = [
            package["name"] for package in selected
            if package in (native_pending if package["source"] == "official" else flatpak_pending)
        ]
        if missing:
            print("INSTALLATION INCOMPLETE — applications missing from their approved sources:")
            for name in missing:
                print(f"  - {name}")
            return 5
        print(f"Verified all {len(selected)} workstation applications and their approved package origins.")
        return 0
    flatpak_selected = [package for package in selected if package["source"] == "flatpak"]
    if not native_pending and not flatpak_pending:
        print("All selected applications are already installed.")
        return 0
    if not args.apply:
        if flatpak_selected and not flatpak_remote_configured():
            print("Flathub will be configured and fallback refs verified during the approved apply run, before native app installation.")
        print("Preflight passed; official native packages will be installed before Flatpak fallbacks.")
        return 0
    if not args.yes:
        answer = input("Install the listed applications using the approved sources? [y/N] ").strip().lower()
        if answer not in {"y", "yes"}:
            print("Application installation cancelled.")
            return 0
    # Resolve and validate all Flatpak fallbacks before installing native applications.
    result = prepare_flatpak_apps(flatpak_selected)
    if result:
        return result
    result = install_official_apps(native_pending)
    if result:
        return result
    result = install_flatpak_apps(flatpak_pending)
    if result:
        return result
    print("Complete workstation application installation completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
