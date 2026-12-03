#!/usr/bin/env python3
"""Read-only post-install acceptance for the complete M1/M1.1 workstation set."""
from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "ci"))
import host_m1_acceptance as baseline  # noqa: E402

EXPECTED_APPLICATIONS = 16
EXPECTED_NATIVE = 12
EXPECTED_FLATPAK = 4


def require(condition: bool, message: str) -> None:
    if not condition:
        raise baseline.AcceptanceError(message)


def verify_complete_application_set(installed: set[str], foreign: set[str]) -> dict[str, int]:
    data = baseline.install_applications.load_manifest()
    selected = baseline.install_applications.resolve_applications(data)
    native = [record for record in selected if record["source"] == "official"]
    flatpak = [record for record in selected if record["source"] == "flatpak"]

    require(
        len(selected) == EXPECTED_APPLICATIONS,
        f"The fixed workstation manifest must contain exactly {EXPECTED_APPLICATIONS} applications.",
    )
    require(
        (len(native), len(flatpak)) == (EXPECTED_NATIVE, EXPECTED_FLATPAK),
        "The fixed workstation manifest must contain 12 official native and 4 Flathub applications.",
    )

    native_total, native_installed = baseline.verify_native_applications(installed, foreign)
    flatpak_total, flatpak_installed = baseline.verify_flatpak_sources(installed, foreign)
    require(
        (native_total, flatpak_total) == (EXPECTED_NATIVE, EXPECTED_FLATPAK),
        "Application source verification returned an unexpected manifest count.",
    )
    require(
        native_installed == native_total,
        f"Only {native_installed} of {native_total} official native application packages are installed.",
    )
    require(
        flatpak_installed == flatpak_total,
        f"Only {flatpak_installed} of {flatpak_total} Flathub fallback applications are installed.",
    )
    return {
        "applications": len(selected),
        "native": native_installed,
        "flatpak": flatpak_installed,
    }


def perform_acceptance() -> dict[str, int]:
    baseline.require_arch_user()
    baseline.read_repository_set()
    installed = baseline.read_installed_packages()
    foreign = baseline.read_foreign_packages()

    base_count = baseline.verify_base_manifest(installed, foreign)
    application_counts = verify_complete_application_set(installed, foreign)
    baseline.verify_plan_only()

    print("PASS: normal non-root Arch desktop user.")
    print("PASS: Pacman repositories are restricted to official core, extra and multilib.")
    print(f"PASS: all {base_count} declared base packages are installed and none is foreign.")
    print(
        "PASS: all 16 workstation applications are installed from approved sources "
        "(12 official native packages and 4 official Flathub applications)."
    )
    print("PASS: base, application and unified-installer dry-runs remain plan-only.")
    print("This check does not launch applications or claim runtime compatibility.")
    print("No package, repository, service, mount, boot or desktop configuration changes were performed.")
    print("No files were written and no filesystems were mounted or modified.")
    return {"base": base_count, **application_counts}


def main() -> int:
    if len(sys.argv) != 1:
        print("Usage: python scripts/ci/host_m1_complete_acceptance.py", file=sys.stderr)
        return 2
    try:
        perform_acceptance()
    except (baseline.AcceptanceError, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"M1 COMPLETE INSTALL ACCEPTANCE REFUSED: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
