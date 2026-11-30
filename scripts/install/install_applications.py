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


def pacman_command(arguments: list[str]) -> list[str]:
    config = os.environ.get("ARCH_HYPRLAND_DESKTOP_PACMAN_CONFIG")
    return (["pacman", "--config", config, *arguments] if config else ["pacman", *arguments])


def run_check(command: list[str]) -> bool:
    if command and command[0] == "pacman":
        command = pacman_command(command[1:])
    try:
        return run_output(command).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def configured_pacman_repositories() -> tuple[set[str], str | None]:
    if not shutil.which("pacman-conf", path="/usr/bin:/bin"):
        return set(), "pacman-conf is required to verify configured package repositories"
    try:
        config = os.environ.get("ARCH_HYPRLAND_DESKTOP_PACMAN_CONFIG")
        command = ["pacman-conf", "--config", config, "--repo-list"] if config else ["pacman-conf", "--repo-list"]
        result = run_output(command)
    except (OSError, subprocess.SubprocessError):
        return set(), "configured Pacman repositories could not be inspected"
    if result.returncode != 0:
        return set(), "configured Pacman repositories could not be inspected"
    repositories = {line.strip() for line in result.stdout.splitlines() if line.strip()}
    if not repositories:
        return set(), "no Pacman repositories are configured"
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
        result = run_output(pacman_command(["-Qm"]), timeout=15)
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
    if not origin or "\\n" in origin:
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
    mode.add_argument("--apply", action="store_true", help="install selected applications")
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
        selected = resolve_profile(data, "desktop")
    except ValueError as exc:
        print(f"APPLICATION VALIDATION FAILED: {exc}", file=sys.stderr)
        return 2

    native_pending, flatpak_pending, blockers = preflight(selected, args.flatpak_will_be_installed)
    print("Application set: complete workstation (fixed; no profile selection)")
    print("PLAN ONLY — no package, repository, or configuration changes will be made." if not args.apply else "Preflight complete; preparing the approved application transaction.")
    if selected:
        print("Selected applications (official native first; Flatpak only as fallback):")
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
    flatpak_selected = [package for package in selected if package["source"] == "flatpak"]
    if not native_pending and not flatpak_pending and not flatpak_selected:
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
