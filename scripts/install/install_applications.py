#!/usr/bin/env python3
"""Install application profiles from official Arch repositories and Flathub."""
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
            raise ValueError(f"invalid package record: {name!r}")
        source = record.get("source")
        if source not in {"official", "flatpak"}:
            raise ValueError(f"{name}: source must be official or flatpak")
        if source == "flatpak" and not APP_ID_RE.fullmatch(record.get("app_id", "")):
            raise ValueError(f"{name}: flatpak packages require a valid app_id")
        if source == "official" and "app_id" in record:
            raise ValueError(f"{name}: official packages cannot define app_id")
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
                raise ValueError(f"{name}: unknown package {package!r}")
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
        profile = profiles[name]
        for child in profile.get("includes", []):
            visit(child)
        for package in profile.get("packages", []):
            if package not in ordered:
                ordered.append(package)
        visiting.remove(name)
        visited.add(name)

    visit(selected)
    return [
        {"name": name, "source": packages[name]["source"],
         **({"app_id": packages[name]["app_id"]} if "app_id" in packages[name] else {})}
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


def preflight(selected: list[dict[str, str]], flatpak_will_be_installed: bool = False) -> tuple[list[dict[str, str]], list[str]]:
    blockers: list[str] = []
    pending: list[dict[str, str]] = []
    official = [p for p in selected if p["source"] == "official"]
    flatpak = [p for p in selected if p["source"] == "flatpak"]

    if official and not shutil.which("pacman"):
        blockers.append("pacman is required for official Arch packages")
    if official and not shutil.which("sudo"):
        blockers.append("sudo is required for official Arch packages")
    flatpak_available = bool(shutil.which("flatpak")) if flatpak else True
    if flatpak and not flatpak_available and flatpak_will_be_installed:
        flatpak_available = bool(shutil.which("pacman")) and run_check(["pacman", "-Si", "flatpak"])
        if flatpak_available:
            print("Flatpak will be installed by the base system transaction before application installation.")
    if flatpak and not flatpak_available:
        blockers.append("flatpak is required; install it from the official Arch repositories")

    for package in selected:
        name, source = package["name"], package["source"]
        if source == "official":
            if run_check(["pacman", "-Q", name]):
                continue
            if not run_check(["pacman", "-Si", name]):
                blockers.append(f"official Arch package is not available in configured metadata: {name}")
            else:
                pending.append(package)
        else:
            if not flatpak_available:
                continue
            app_id = package["app_id"]
            if run_check(["flatpak", "info", "--system", app_id]):
                continue
            if flatpak_remote_configured():
                if not run_check(["flatpak", "remote-info", "--system", "flathub", app_id]):
                    blockers.append(f"Flathub application is not available in configured metadata: {app_id}")
            pending.append(package)

    if not blockers:
        names = [p["name"] for p in pending if p["source"] == "official"]
        if names and not run_check(["pacman", "-Sp", "--needed", "--print-format", "%n", *names]):
            blockers.append(f"official package dependency resolution failed for: {', '.join(names)}")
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
        app_id = package["app_id"]
        if run_check(["flatpak", "info", "--system", app_id]):
            continue
        if not run_check(["flatpak", "remote-info", "--system", "flathub", app_id]):
            print(f"BLOCKED — Flathub application unavailable: {app_id}", file=sys.stderr)
            return 4
    app_ids = [p["app_id"] for p in packages
               if not run_check(["flatpak", "info", "--system", p["app_id"]])]
    if app_ids:
        result = subprocess.run(
            ["sudo", "flatpak", "install", "--system", "--noninteractive",
             "--assumeyes", "flathub", *app_ids], check=False
        )
        return result.returncode
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="show the plan without changing the system (default)")
    mode.add_argument("--apply", action="store_true", help="install the selected applications")
    parser.add_argument("--profile", default="desktop", help="profile name (default: desktop)")
    parser.add_argument("--flatpak-will-be-installed", action="store_true", help="allow first-run preflight when the base transaction will install Flatpak")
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
    print("PLAN ONLY — no package, repository, or configuration changes will be made." if not args.apply else "Preflight complete; preparing the approved package transaction.")
    if selected:
        print("Selected applications:")
        for package in selected:
            state = "already installed" if package not in pending else "planned"
            detail = package.get("app_id", package["name"])
            print(f"  {package['source']:8} {package['name']} [{detail}] ({state})")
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
        if any(p["source"] == "flatpak" for p in pending) and not flatpak_remote_configured():
            print("Flathub will be configured during the approved apply run; app IDs will be verified before installation.")
        print("Availability and dependency preflight passed; package managers will re-check the transaction when approved.")
        return 0
    if not args.yes:
        answer = input("Install the listed applications? [y/N] ").strip().lower()
        if answer not in {"y", "yes"}:
            print("Application installation cancelled.")
            return 0

    official = [p["name"] for p in pending if p["source"] == "official"]
    if official:
        result = subprocess.run(["sudo", "pacman", "-S", "--needed", *official], check=False)
        if result.returncode:
            return result.returncode
    flatpak_result = install_flatpak_apps([p for p in pending if p["source"] == "flatpak"])
    if flatpak_result:
        return flatpak_result
    print("Application profile installation completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
