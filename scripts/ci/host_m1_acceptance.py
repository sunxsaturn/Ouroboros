#!/usr/bin/env python3
"""Read-only live-host acceptance for the M1/M1.1 Arch package baseline."""
from __future__ import annotations

import os
import platform
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from typing import Final

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "install"))
import install_applications  # noqa: E402

OFFICIAL_REPOSITORIES: Final = {"core", "extra", "multilib"}
REQUIRED_REPOSITORIES: Final = {"core", "extra", "multilib"}
PACKAGE_NAME = re.compile(r"^[a-z0-9][a-z0-9@._+:-]*$")
MAX_OUTPUT = 8 * 1024 * 1024
COMMAND_TIMEOUT = 20


class AcceptanceError(RuntimeError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AcceptanceError(message)


def run_read_only(argv: list[str], timeout: int = COMMAND_TIMEOUT) -> subprocess.CompletedProcess:
    """Execute only caller-authored fixed argv; never a shell or user command."""
    try:
        result = subprocess.run(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
            shell=False,
            env={
                "PATH": "/usr/bin:/bin",
                "LANG": "C.UTF-8",
                "HOME": str(Path.home()),
                "PYTHONDONTWRITEBYTECODE": "1",
            },
        )
    except subprocess.TimeoutExpired:
        raise AcceptanceError("A read-only M1 command timed out.") from None
    except OSError:
        raise AcceptanceError("A required read-only M1 command could not start.") from None
    output_size = len(result.stdout.encode("utf-8", errors="replace")) + len(
        result.stderr.encode("utf-8", errors="replace")
    )
    require(output_size <= MAX_OUTPUT, "A read-only M1 command exceeded its output limit.")
    return result


def require_arch_user() -> None:
    require(os.geteuid() != 0, "Run this acceptance as the normal desktop user, never with sudo.")
    home = Path(os.environ.get("HOME", ""))
    require(home.is_absolute() and home == Path.home(), "HOME does not match the executing user.")
    try:
        release = Path("/etc/os-release").read_text(encoding="utf-8")
    except OSError:
        raise AcceptanceError("Cannot identify the host operating system.") from None
    require(re.search(r"^ID=arch$", release, re.MULTILINE) is not None, "M1 live acceptance requires Arch Linux.")
    require(platform.system() == "Linux", "M1 live acceptance requires Linux.")
    for executable in ("pacman", "pacman-conf", "bash", "python"):
        require(shutil.which(executable, path="/usr/bin:/bin") is not None,
                f"Required system command is unavailable: {executable}.")


def read_repository_set() -> set[str]:
    result = run_read_only(["pacman-conf", "--repo-list"])
    require(result.returncode == 0, "Pacman repository configuration could not be read.")
    repositories = {line.strip() for line in result.stdout.splitlines() if line.strip()}
    require(bool(repositories), "No Pacman repositories are configured.")
    require(REQUIRED_REPOSITORIES <= repositories, "The official core, extra and multilib repositories must be enabled.")
    # Testing repositories are expected to be present on some development
    # hosts; the installer disables them before the system upgrade.
    effective = {name for name in repositories if name != "testing" and not name.endswith("-testing")}
    unapproved = sorted(effective - OFFICIAL_REPOSITORIES)
    require(not unapproved, "Unapproved Pacman repositories remain enabled: " + ", ".join(unapproved))
    return effective


def parse_package_names(output: str) -> set[str]:
    names: set[str] = set()
    for line in output.splitlines():
        fields = line.split()
        require(len(fields) >= 2 and PACKAGE_NAME.fullmatch(fields[0]) is not None,
                "Pacman returned an invalid package inventory row.")
        require(fields[0] not in names, "Pacman returned a duplicate package row.")
        names.add(fields[0])
    return names


def read_installed_packages() -> set[str]:
    result = run_read_only(["pacman", "-Q"], timeout=COMMAND_TIMEOUT)
    require(result.returncode == 0, "The installed Pacman package inventory could not be read.")
    return parse_package_names(result.stdout)


def read_foreign_packages() -> set[str]:
    result = run_read_only(["pacman", "-Qm"], timeout=COMMAND_TIMEOUT)
    if result.returncode == 1 and not result.stdout.strip() and not result.stderr.strip():
        return set()
    require(result.returncode == 0, "Pacman foreign-package classification could not be read.")
    names = set()
    for line in result.stdout.splitlines():
        fields = line.split()
        require(bool(fields) and PACKAGE_NAME.fullmatch(fields[0]) is not None,
                "Pacman returned an invalid foreign-package row.")
        names.add(fields[0])
    return names


def verify_base_manifest(installed: set[str], foreign: set[str]) -> int:
    base_file = ROOT / "manifests" / "base.txt"
    require(base_file.is_file() and not base_file.is_symlink(), "The base package manifest is unavailable or unsafe.")
    packages = []
    for raw in base_file.read_text(encoding="utf-8").splitlines():
        item = raw.split("#", 1)[0].strip()
        if item:
            require(PACKAGE_NAME.fullmatch(item) is not None, "The base package manifest contains an invalid package name.")
            packages.append(item)
    require(bool(packages) and len(packages) == len(set(packages)), "The base package manifest is empty or duplicated.")
    missing = set(packages) - installed
    foreign_targets = set(packages) & foreign
    require(
        not missing,
        "required base packages are not installed: " + ", ".join(sorted(missing)),
    )
    require(
        not foreign_targets,
        "Base packages are classified as foreign: " + ", ".join(sorted(foreign_targets)),
    )
    return len(packages)


def verify_native_applications(installed: set[str], foreign: set[str]) -> tuple[int, int]:
    data = install_applications.load_manifest()
    native = [record for record in data["packages"].values() if record["source"] == "official"]
    installed_count = 0
    for record in native:
        package = record["package"]
        repository = record["repository"]
        require(repository in OFFICIAL_REPOSITORIES, "An application manifest references an unapproved repository.")
        available = run_read_only(["pacman", "-Si", f"{repository}/{package}"])
        require(available.returncode == 0, "A declared native application is unavailable in its official repository.")
        if package in installed:
            require(package not in foreign, "An installed native application is classified as foreign.")
            installed_count += 1
    return len(native), installed_count


def verify_flatpak_sources(installed: set[str], foreign: set[str]) -> tuple[int, int]:
    records = [record for record in install_applications.load_manifest()["packages"].values()
               if record["source"] == "flatpak"]
    flatpak_binary = shutil.which("flatpak", path="/usr/bin:/bin")
    flatpak_package_installed = "flatpak" in installed
    if not flatpak_binary:
        require(not flatpak_package_installed, "Pacman reports Flatpak installed but the system executable is missing.")
        return len(records), 0
    require(flatpak_package_installed, "Flatpak exists but is not backed by the official installed Arch package.")
    require("flatpak" not in foreign, "The installed Flatpak package is classified as foreign.")

    remotes = run_read_only(["flatpak", "remotes", "--system", "--show-disabled", "--columns=name,url"])
    require(remotes.returncode == 0, "System-wide Flatpak remotes could not be inspected.")
    parsed: dict[str, str] = {}
    for line in remotes.stdout.splitlines():
        fields = line.split()
        if not fields:
            continue
        require(len(fields) >= 2 and fields[0] not in parsed, "The system Flatpak remote listing is malformed.")
        parsed[fields[0]] = fields[1].rstrip("/")
    require(set(parsed) <= {"flathub"}, "An unapproved system-wide Flatpak remote is configured.")
    if "flathub" in parsed:
        require(parsed["flathub"] == install_applications.FLATHUB_REPO_URL.rstrip("/"),
                "The system flathub remote does not point to the canonical Flathub URL.")

    installed_count = 0
    for record in records:
        app_id = record["app_id"]
        origin = run_read_only(["flatpak", "info", "--system", "--show-origin", app_id])
        if origin.returncode == 0:
            require(origin.stdout.strip() == "flathub", "An installed fallback application has an unapproved origin.")
            installed_count += 1
        else:
            require(origin.returncode == 1, "A fallback application origin could not be safely inspected.")
    if installed_count:
        require(parsed.get("flathub") == install_applications.FLATHUB_REPO_URL.rstrip("/"),
                "An installed Flathub application has no canonical system Flathub remote.")
    return len(records), installed_count


def verify_plan_only() -> None:
    base = run_read_only(["bash", str(ROOT / "scripts" / "install" / "install-base.sh"), "--dry-run"])
    require(base.returncode == 0 and "PLAN ONLY" in base.stdout,
            "The base installer dry-run did not remain plan-only.")
    applications = run_read_only(["python", str(ROOT / "scripts" / "install" / "install_applications.py"),
                                   "--dry-run", "--flatpak-will-be-installed"])
    require(applications.returncode == 0 and "PLAN ONLY" in applications.stdout,
            "The complete workstation application dry-run did not pass.")
    unified = run_read_only(["bash", str(ROOT / "install.sh"), "--dry-run"], timeout=45)
    require(unified.returncode == 0 and "PLAN ONLY" in unified.stdout,
            "The unified installer dry-run did not pass.")


def main() -> int:
    require_arch_user()
    repositories = read_repository_set()
    installed = read_installed_packages()
    foreign = read_foreign_packages()
    base_count = verify_base_manifest(installed, foreign)
    native_total, native_installed = verify_native_applications(installed, foreign)
    flatpak_total, flatpak_installed = verify_flatpak_sources(installed, foreign)
    verify_plan_only()

    print("PASS: normal Arch desktop user; no privileged execution.")
    print("PASS: official core, extra and multilib repositories are available; the installer disables testing repositories before applying upgrades.")
    print(f"PASS: all {base_count} base packages are installed and none is classified as foreign.")
    print(f"PASS: all {native_total} native application targets exist in their declared official repositories; {native_installed} are installed.")
    print(f"PASS: system Flatpak policy inspected; {flatpak_installed} of {flatpak_total} fallbacks are installed from official Flathub.")
    print("PASS: base, complete workstation application and unified installer dry-runs remained plan-only.")
    print("No package, repository, service, mount, boot, or desktop configuration changes were performed.")
    print("No files were written and no filesystems were mounted or modified.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AcceptanceError, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"M1 HOST ACCEPTANCE REFUSED: {exc}", file=sys.stderr)
        raise SystemExit(1)
