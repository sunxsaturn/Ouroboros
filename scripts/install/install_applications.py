#!/usr/bin/env python3
"""Install all user-facing applications from the fixed Flathub remote."""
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
PACKAGE_RE = re.compile(r"^[a-z0-9][a-z0-9@._+:-]*$")
APP_ID_RE = re.compile(r"^[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+$")
BRANCH_RE = re.compile(r"^[A-Za-z0-9._-]+$")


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
        if record.get("source") != "flatpak":
            raise ValueError(f"{name}: every application must use the flatpak source")
        if not APP_ID_RE.fullmatch(record.get("app_id", "")):
            raise ValueError(f"{name}: a valid Flatpak app_id is required")
        if "branch" in record and not BRANCH_RE.fullmatch(record["branch"]):
            raise ValueError(f"{name}: invalid Flatpak branch")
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
    return [
        {"name": name, "source": "flatpak", "app_id": packages[name]["app_id"],
         **({"branch": packages[name]["branch"]} if "branch" in packages[name] else {})}
        for name in ordered
    ]


def run_check(command: list[str]) -> bool:
    try:
        return subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              check=False).returncode == 0
    except OSError:
        return False


def flatpak_remote_configured() -> bool:
    try:
        result = subprocess.run(
            ["flatpak", "remotes", "--columns=name"], capture_output=True,
            text=True, check=False
        )
        return result.returncode == 0 and "flathub" in result.stdout.split()
    except OSError:
        return False


def flatpak_ref(package: dict[str, str]) -> str:
    suffix = f"//{package['branch']}" if package.get("branch") else ""
    return package["app_id"] + suffix


def preflight(selected: list[dict[str, str]], flatpak_will_be_installed: bool = False) -> tuple[list[dict[str, str]], list[str]]:
    blockers: list[str] = []
    if not selected:
        return [], blockers
    flatpak_available = bool(shutil.which("flatpak"))
    if not flatpak_available and flatpak_will_be_installed:
        flatpak_available = bool(shutil.which("pacman")) and run_check(["pacman", "-Si", "flatpak"])
        if flatpak_available:
            print("Flatpak will be installed by the base system transaction before applications.")
    if not flatpak_available:
        return [], ["flatpak is required; the base installer provides it from official Arch repositories"]

    pending = []
    remote_ready = flatpak_remote_configured()
    for package in selected:
        ref = flatpak_ref(package)
        if run_check(["flatpak", "info", "--system", ref]):
            continue
        if remote_ready and not run_check(["flatpak", "remote-info", "--system", "flathub", ref]):
            blockers.append(f"Flathub application or branch is unavailable: {ref}")
        pending.append(package)
    return pending, blockers


def install_flatpak_apps(packages: list[dict[str, str]]) -> int:
    if not packages:
        return 0
    if not run_check(["flatpak", "remotes", "--columns=name"]):
        return 4
    if not flatpak_remote_configured():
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
    refs = [flatpak_ref(p) for p in packages
            if not run_check(["flatpak", "info", "--system", flatpak_ref(p)])]
    if refs:
        result = subprocess.run(
            ["sudo", "flatpak", "install", "--system", "--noninteractive",
             "--assumeyes", "flathub", *refs], check=False
        )
        return result.returncode
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="show the plan without changing the system (default)")
    mode.add_argument("--apply", action="store_true", help="install the selected Flatpak applications")
    parser.add_argument("--profile", default="desktop", help="profile name (default: desktop)")
    parser.add_argument("--flatpak-will-be-installed", action="store_true", help="allow clean-install preflight before the base transaction installs Flatpak")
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

    pending, blockers = preflight(selected, args.flatpak_will_be_installed)
    print(f"Application profile: {args.profile}")
    print("PLAN ONLY — no package, repository, or configuration changes will be made." if not args.apply else "Preflight complete; preparing the approved Flatpak transaction.")
    if selected:
        print("Selected Flatpak applications:")
        for package in selected:
            state = "already installed" if package not in pending else "planned"
            print(f"  {package['name']:24} {flatpak_ref(package)} ({state})")
    else:
        print("This profile contains no applications.")
    if blockers:
        print("BLOCKED — resolve these items before any changes:")
        for blocker in blockers:
            print(f"  - {blocker}")
        return 4
    if not pending:
        print("All selected applications are already installed.")
        return 0
    if not args.apply:
        if not flatpak_remote_configured():
            print("Flathub will be configured during the approved apply run; every app ID and branch will be verified before installation.")
        print("Flatpak preflight passed; installation will be rechecked after explicit approval.")
        return 0
    if not args.yes:
        answer = input("Install the listed Flatpak applications? [y/N] ").strip().lower()
        if answer not in {"y", "yes"}:
            print("Application installation cancelled.")
            return 0
    result = install_flatpak_apps(pending)
    if result:
        return result
    print("Flatpak application profile installation completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
