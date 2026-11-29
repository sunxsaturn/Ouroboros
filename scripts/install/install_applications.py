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
    profiles, packages = data.get("profiles"), data.get("packages")
    if not isinstance(profiles, dict) or not profiles:
        raise ValueError("application manifest must define profiles")
    if not isinstance(packages, dict) or not packages:
        raise ValueError("application manifest must define packages")
    for name, record in packages.items():
        if not PACKAGE_RE.fullmatch(name) or not isinstance(record, dict):
            raise ValueError(f"invalid application record: {name!r}")
        source = record.get("source")
        if source == "official":
            if not PACKAGE_RE.fullmatch(record.get("package", "")):
                raise ValueError(f"{name}: a valid official Arch package name is required")
            if record.get("repository") not in OFFICIAL_REPOSITORIES:
                raise ValueError(f"{name}: repository must be one of {', '.join(sorted(OFFICIAL_REPOSITORIES))}")
            if "app_id" in record or "branch" in record:
                raise ValueError(f"{name}: native records cannot contain Flatpak fields")
        elif source == "flatpak":
            if not APP_ID_RE.fullmatch(record.get("app_id", "")):
                raise ValueError(f"{name}: a valid Flatpak app_id is required")
            if "package" in record or "repository" in record:
                raise ValueError(f"{name}: Flatpak records cannot contain native package fields")
            if "branch" in record and not BRANCH_RE.fullmatch(record["branch"]):
                raise ValueError(f"{name}: invalid Flatpak branch")
        else:
            raise ValueError(f"{name}: source must be official or flatpak; AUR is forbidden")
    for name, profile in profiles.items():
        if not re.fullmatch(r"[a-z][a-z0-9_-]*", name) or not isinstance(profile, dict):
            raise ValueError(f"invalid profile: {name!r}")
        includes, entries = profile.get("includes", []), profile.get("packages", [])
        if not isinstance(includes, list) or not isinstance(entries, list):
            raise ValueError(f"{name}: includes and packages must be arrays")
        if len(includes) != len(set(includes)) or len(entries) != len(set(entries)):
            raise ValueError(f"{name}: duplicate profile entries")
        for child in includes:
            if child not in profiles:
                raise ValueError(f"{name}: unknown included profile {child!r}")
        for package in entries:
            if package not in packages:
                raise ValueError(f"{name}: unknown application {package!r}")
    for name in profiles:
        resolve_profile(data, name)
    return data


def resolve_profile(data: dict[str, Any], selected: str) -> list[dict[str, str]]:
    profiles, packages = data["profiles"], data["packages"]
    if selected not in profiles:
        raise ValueError(f"unknown profile {selected!r}; choose: {', '.join(sorted(profiles))}")
    ordered: list[str] = []
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(name: str) -> None:
        if name in visiting:
            raise ValueError(f"profile dependency cycle involving {name!r}")
        if name in visited:
            return
        visiting.add(name)
        for child in profiles[name].get("includes", []):
            visit(child)
        for package in profiles[name].get("packages", []):
            if package not in ordered:
                ordered.append(package)
        visiting.remove(name)
        visited.add(name)

    visit(selected)
    return [{"name": name, **packages[name]} for name in ordered]


def run_check(command: list[str]) -> bool:
    try:
        return subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              check=False).returncode == 0
    except OSError:
        return False


def flatpak_remote_configured() -> bool:
    try:
        result = subprocess.run(
            ["flatpak", "remotes", "--system", "--columns=name,url"], capture_output=True,
            text=True, check=False
        )
        if result.returncode:
            return False
        for line in result.stdout.splitlines():
            fields = line.split()
            if fields and fields[0] == "flathub":
                return len(fields) >= 2 and fields[1].rstrip("/") == FLATHUB_REPO_URL.rstrip("/")
        return False
    except OSError:
        return False


def flatpak_ref(package: dict[str, str]) -> str:
    suffix = f"//{package['branch']}" if package.get("branch") else ""
    return package["app_id"] + suffix


def preflight(selected: list[dict[str, str]], flatpak_will_be_installed: bool = False):
    native_pending: list[dict[str, str]] = []
    flatpak_pending: list[dict[str, str]] = []
    blockers: list[str] = []
    native = [p for p in selected if p["source"] == "official"]
    flatpak = [p for p in selected if p["source"] == "flatpak"]

    if native:
        if not shutil.which("pacman"):
            blockers.append("pacman is required for official Arch application packages")
        else:
            for package in native:
                name = package["package"]
                qualified = f"{package['repository']}/{name}"
                if run_check(["pacman", "-Q", name]):
                    continue
                if not run_check(["pacman", "-Si", qualified]):
                    if package["repository"] == "multilib":
                        blockers.append(f"{qualified} is unavailable; enable the official [multilib] repository in /etc/pacman.conf")
                    else:
                        blockers.append(f"not available in the official {package['repository']} repository: {name}")
                else:
                    native_pending.append(package)

    if flatpak:
        flatpak_available = bool(shutil.which("flatpak"))
        if not flatpak_available and flatpak_will_be_installed:
            flatpak_available = bool(shutil.which("pacman")) and run_check(["pacman", "-Si", "extra/flatpak"])
            if flatpak_available:
                print("Flatpak will be installed from the official Arch repositories before fallback applications.")
        if not flatpak_available:
            blockers.append("Flatpak is required for fallback applications; it must come from official Arch repositories")
        else:
            remote_ready = flatpak_remote_configured()
            for package in flatpak:
                ref = flatpak_ref(package)
                if run_check(["flatpak", "info", "--system", ref]):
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
    if not shutil.which("flatpak"):
        result = subprocess.run(
            ["sudo", "pacman", "-S", "--needed", "--noconfirm", "extra/flatpak"], check=False
        )
        if result.returncode:
            return result.returncode
    try:
        result = subprocess.run(
            ["flatpak", "remotes", "--columns=name,url"], capture_output=True,
            text=True, check=False
        )
    except OSError:
        return 4
    if result.returncode:
        return result.returncode
    flathub_url = None
    for line in result.stdout.splitlines():
        fields = line.split()
        if fields and fields[0] == "flathub":
            flathub_url = fields[1] if len(fields) >= 2 else ""
            break
    if flathub_url is not None and flathub_url.rstrip("/") != FLATHUB_REPO_URL.rstrip("/"):
        print("BLOCKED — an existing flathub remote does not point to the official Flathub repository.", file=sys.stderr)
        return 4
    if flathub_url is None:
        result = subprocess.run(
            ["sudo", "flatpak", "remote-add", "--system", "--if-not-exists",
             "flathub", FLATHUB_URL], check=False
        )
        if result.returncode:
            return result.returncode
    for package in packages:
        ref = flatpak_ref(package)
        if not run_check(["flatpak", "info", "--system", ref]) and not run_check(
            ["flatpak", "remote-info", "--system", "flathub", ref]
        ):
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
    mode.add_argument("--apply", action="store_true", help="install selected applications")
    parser.add_argument("--profile", default="desktop", help="profile name (default: desktop)")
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
        selected = resolve_profile(data, args.profile)
    except ValueError as exc:
        print(f"APPLICATION VALIDATION FAILED: {exc}", file=sys.stderr)
        return 2

    native_pending, flatpak_pending, blockers = preflight(selected, args.flatpak_will_be_installed)
    print(f"Application profile: {args.profile}")
    print("PLAN ONLY — no package, repository, or configuration changes will be made." if not args.apply else "Preflight complete; preparing the approved application transaction.")
    if selected:
        print("Selected applications (official native first; Flatpak only as fallback):")
        for package in selected:
            pending = native_pending if package["source"] == "official" else flatpak_pending
            detail = f"{package['repository']}/{package['package']}" if package["source"] == "official" else flatpak_ref(package)
            state = "already installed" if package not in pending else "planned"
            print(f"  {package['name']:24} {detail} [{package['source']}] ({state})")
    else:
        print("This profile contains no applications.")
    if blockers:
        print("BLOCKED — resolve these items before any changes:")
        for blocker in blockers:
            print(f"  - {blocker}")
        return 4
    if not native_pending and not flatpak_pending:
        print("All selected applications are already installed.")
        return 0
    if not args.apply:
        if flatpak_pending and not flatpak_remote_configured():
            print("Flathub will be configured and fallback refs verified during the approved apply run, before native app installation.")
        print("Preflight passed; official native packages will be installed before Flatpak fallbacks.")
        return 0
    if not args.yes:
        answer = input("Install the listed applications using the approved sources? [y/N] ").strip().lower()
        if answer not in {"y", "yes"}:
            print("Application installation cancelled.")
            return 0
    # Resolve and validate all Flatpak fallbacks before installing native applications.
    result = prepare_flatpak_apps(flatpak_pending)
    if result:
        return result
    result = install_official_apps(native_pending)
    if result:
        return result
    result = install_flatpak_apps(flatpak_pending)
    if result:
        return result
    print("Application profile installation completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
