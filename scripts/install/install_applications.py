#!/usr/bin/env python3
"""Install selected application profiles with fail-closed source preflight."""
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
PACKAGE_RE = re.compile(r"^[a-z0-9][a-z0-9@._+:-]*$")


def load_manifest(path: Path = MANIFEST) -> dict[str, Any]:
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ValueError(f"cannot read application manifest: {exc}") from exc
    profiles = data.get("profiles")
    packages = data.get("packages")
    if not isinstance(profiles, dict) or not profiles:
        raise ValueError("application manifest must define profiles")
    if not isinstance(packages, dict) or not packages:
        raise ValueError("application manifest must define packages")
    for name, record in packages.items():
        if not PACKAGE_RE.fullmatch(name) or not isinstance(record, dict):
            raise ValueError(f"invalid package record: {name!r}")
        if record.get("source") not in {"official", "aur"}:
            raise ValueError(f"{name}: source must be official or aur")
    for name, profile in profiles.items():
        if not re.fullmatch(r"[a-z][a-z0-9_-]*", name) or not isinstance(profile, dict):
            raise ValueError(f"invalid profile: {name!r}")
        includes = profile.get("includes", [])
        entries = profile.get("packages", [])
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
    profiles = data["profiles"]
    packages = data["packages"]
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
    return [{"name": name, "source": packages[name]["source"]} for name in ordered]


def run_check(command: list[str]) -> bool:
    try:
        return subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              check=False).returncode == 0
    except OSError:
        return False


def preflight(selected: list[dict[str, str]], allow_aur: bool) -> tuple[list[dict[str, str]], list[str]]:
    blockers: list[str] = []
    pending: list[dict[str, str]] = []
    official = [p for p in selected if p["source"] == "official"]
    aur = [p for p in selected if p["source"] == "aur"]

    if official and not shutil.which("pacman"):
        blockers.append("pacman is required for official Arch packages")
    if official and not shutil.which("sudo"):
        blockers.append("sudo is required for official Arch packages")
    if aur and not allow_aur:
        blockers.append("the selected profile includes AUR packages; explicitly add --allow-aur")
    if aur and allow_aur and not shutil.which("paru"):
        blockers.append("AUR packages require an already-installed paru helper; the installer will not bootstrap one")

    for package in selected:
        name, source = package["name"], package["source"]
        if run_check(["pacman", "-Q", name]):
            continue
        if source == "aur" and not allow_aur:
            pending.append(package)
            continue
        if source == "aur" and not shutil.which("paru"):
            pending.append(package)
            continue
        query = ["pacman", "-Si", name] if source == "official" else ["paru", "-Si", name]
        if not run_check(query):
            blockers.append(f"{source} package is not available in configured package metadata: {name}")
        else:
            pending.append(package)

    # Print-only sync operations resolve dependencies without downloading or installing.
    if not blockers:
        for source, command in (("official", "pacman"), ("aur", "paru")):
            names = [p["name"] for p in pending if p["source"] == source]
            if names and not run_check([command, "-Sp", "--needed", "--print-format", "%n", *names]):
                blockers.append(f"{source} dependency resolution failed for: {', '.join(names)}")
    return pending, blockers


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="show the plan without changing the system (default)")
    mode.add_argument("--apply", action="store_true", help="install the selected applications")
    parser.add_argument("--profile", default="desktop", help="profile name (default: desktop)")
    parser.add_argument("--allow-aur", action="store_true", help="permit AUR packages through an existing paru installation")
    parser.add_argument("--yes", action="store_true", help="skip the helper confirmation after the unified installer confirmation")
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

    pending, blockers = preflight(selected, args.allow_aur)
    print(f"Application profile: {args.profile}")
    print("PLAN ONLY — no package, repository, or configuration changes will be made." if not args.apply else "Preflight complete; preparing the approved package transaction.")
    if selected:
        print("Selected packages:")
        for package in selected:
            state = "already installed" if package not in pending else "planned"
            print(f"  {package['source']:8} {package['name']} ({state})")
    else:
        print("This profile contains no packages.")
    if blockers:
        print("BLOCKED — resolve these items before any changes:")
        for blocker in blockers:
            print(f"  - {blocker}")
        return 4
    if not pending:
        print("All selected applications are already installed.")
        return 0
    if not args.apply:
        print("Availability preflight passed. Package-manager dependency resolution occurs during the approved transaction.")
        return 0
    if not args.yes:
        answer = input("Install the listed applications? [y/N] ").strip().lower()
        if answer not in {"y", "yes"}:
            print("Application installation cancelled.")
            return 0

    official = [p["name"] for p in pending if p["source"] == "official"]
    aur = [p["name"] for p in pending if p["source"] == "aur"]
    if official:
        result = subprocess.run(["sudo", "pacman", "-S", "--needed", *official], check=False)
        if result.returncode:
            return result.returncode
    if aur:
        # paru is intentionally invoked as the unprivileged user; PKGBUILDs are external code.
        result = subprocess.run(["paru", "-S", "--needed", *aur], check=False)
        if result.returncode:
            return result.returncode
    print("Application profile installation completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
