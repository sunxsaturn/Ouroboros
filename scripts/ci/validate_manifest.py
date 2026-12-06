#!/usr/bin/env python3
"""Validate project manifests and safety-critical defaults using stdlib only."""
from __future__ import annotations

import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGE_RE = re.compile(r"^[a-z0-9][a-z0-9@._+:-]*$")


def read_packages(path: Path) -> list[str]:
    packages: list[str] = []
    for line_number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        entry = raw.split("#", 1)[0].strip()
        if not entry:
            continue
        if not PACKAGE_RE.fullmatch(entry):
            raise ValueError(f"{path.relative_to(ROOT)}:{line_number}: invalid package token: {entry!r}")
        packages.append(entry)
    if not packages:
        raise ValueError(f"{path.relative_to(ROOT)}: package manifest is empty")
    seen: set[str] = set()
    duplicates: set[str] = set()
    for name in packages:
        if name in seen:
            duplicates.add(name)
        seen.add(name)
    if duplicates:
        raise ValueError(f"{path.relative_to(ROOT)}: duplicate packages: {', '.join(duplicates)}")
    return packages


def validate() -> list[str]:
    sys.path.insert(0, str(ROOT / "scripts" / "install"))
    import install_applications

    manifest = ROOT / "manifests/base.txt"
    config_path = ROOT / "config/desktop.toml"
    packages = read_packages(manifest)
    if "util-linux" not in packages:
        raise ValueError("the base manifest must explicitly install util-linux for lsblk/findmnt storage safety checks")
    if "pacman-contrib" not in packages:
        raise ValueError("the base manifest must install pacman-contrib so safe checkupdates checks and downloads are available")
    if "fakeroot" not in packages:
        raise ValueError("the base manifest must install fakeroot because checkupdates requires it")
    config = tomllib.loads(config_path.read_text(encoding="utf-8"))
    application_data = install_applications.load_manifest(ROOT / "manifests/applications.toml")
    if set(application_data) != {"workstation", "packages"}:
        raise ValueError("the manifest must define exactly one fixed workstation application set")
    selected_applications = install_applications.resolve_applications(application_data)
    selected_names = {item["name"] for item in selected_applications}
    if selected_names != set(application_data["packages"]):
        raise ValueError("the fixed workstation set must include every declared application")

    # Keep the application apply path unattended. Preflight is the safety gate;
    # privileged authorization remains the operating system's responsibility.
    application_source = (ROOT / "scripts/install/install_applications.py").read_text(encoding="utf-8")
    if re.search(r"\binput\s*\(", application_source):
        raise ValueError("application installation must not request interactive confirmation")
    if 'add_argument("--yes"' in application_source:
        raise ValueError("application installation must not depend on a confirmation-bypass flag")
    transaction_source = (ROOT / "scripts/maintenance/project-update-transaction.py").read_text(encoding="utf-8")
    if '"--apply", "--yes"' in transaction_source:
        raise ValueError("the unified installer must not pass an obsolete confirmation flag")
    base_installer_source = (ROOT / "scripts/install/install-base.sh").read_text(encoding="utf-8")
    if "--noconfirm" not in base_installer_source or "--noconfirm" not in application_source:
        raise ValueError("Pacman installation commands must remain non-interactive")
    if "--noninteractive" not in application_source or "--assumeyes" not in application_source:
        raise ValueError("Flatpak installation commands must remain non-interactive")

    storage = config.get("storage", {})
    if "protected_device_models" in storage or "owner_managed_mounts" in storage:
        raise ValueError("storage must not exclude disks by model or require a special owner-only mount allowlist")
    if storage.get("automatic_mounting") != "all-eligible-supported-data-filesystems":
        raise ValueError("storage must mount every eligible supported data filesystem")
    if storage.get("boot_persistence") != "etc-fstab-nofail":
        raise ValueError("automatic data mounts must use persistent nofail fstab entries")
    if not (ROOT / "scripts/install/discover-data-disks.py").is_file():
        raise ValueError("automatic data-volume discovery helper is required")
    display = config.get("display", {})
    if display.get("mode_policy") != "highest-resolution-then-highest-refresh-at-that-resolution":
        raise ValueError("display mode policy must select the highest resolution, then refresh at that resolution")
    if display.get("selection_timing") != "hyprland-start-after-mode-enumeration":
        raise ValueError("display selection must wait until Hyprland has enumerated connected outputs")
    if display.get("connector_policy") != "runtime-detected":
        raise ValueError("display connectors must be detected at runtime, not hardcoded")
    if display.get("fallback_mode") != "preferred":
        raise ValueError("display startup must retain the safe preferred-mode fallback")
    if config.get("keyboard", {}).get("layout") != "us" or config.get("keyboard", {}).get("variant") != "intl":
        raise ValueError("keyboard baseline must remain us(intl)")
    if config.get("session", {}).get("automatic_screen_off") is not False:
        raise ValueError("automatic screen-off must remain disabled")
    if config.get("session", {}).get("inactivity_lock") is not False:
        raise ValueError("inactivity lock must remain disabled")

    required_assets = (
        "config/hyprland/hyprland.lua",
        "config/waybar/config.jsonc",
        "config/waybar/themes/dark.css",
        "config/waybar/themes/light.css",
        "config/fuzzel/themes/dark.ini",
        "config/fuzzel/themes/light.ini",
        "config/qt-colors/dark.conf",
        "config/qt-colors/light.conf",
        "config/zsh/.zshrc",
        "config/sddm/ouroboros-glass/metadata.desktop",
        "config/sddm/ouroboros-glass/theme.conf",
        "config/sddm/ouroboros-glass/Main.qml",
        "config/sddm/ouroboros-glass/arrow-down.svg",
        "config/sddm/90-ouroboros.conf",
        "scripts/settings/keybindings.py",
        "scripts/audio/__init__.py",
        "scripts/audio/volume.py",
        "config/wireplumber/51-h510-soft-mixer.conf",
        "scripts/settings/monitor_auto.py",
        "scripts/power_menu/app.py",
        "scripts/wallpaper/app.py",
        "scripts/wallpaper/engine.py",
        "scripts/session/startup.py",
        "scripts/control_center/app.py",
        "systemd/user/arch-hyprland-awww.service",
        "systemd/user/arch-hyprland-waybar.service",
        "systemd/user/arch-hyprland-wallpaper.service",
        "systemd/user/arch-hyprland-wallpaper.timer",
        "systemd/user/arch-hyprland-wallpaper-restore.service",
    )
    missing_assets = [name for name in required_assets if not (ROOT / name).is_file()]
    if missing_assets:
        raise ValueError("required workstation configuration or theme assets are missing: " + ", ".join(missing_assets))

    sddm_defaults = (ROOT / "config/sddm/90-ouroboros.conf").read_text(encoding="utf-8")
    if "[Theme]" not in sddm_defaults or "Current=ouroboros-glass" not in sddm_defaults:
        raise ValueError("the first-install SDDM configuration must select Ouroboros Glass")
    core_services = (ROOT / "scripts/install/enable-core-services.sh").read_text(encoding="utf-8")
    if 'DEFAULT_TARGET="graphical.target"' not in core_services or 'systemctl set-default "$DEFAULT_TARGET"' not in core_services:
        raise ValueError("the installer must select graphical.target so SDDM can start at boot")

    hyprland = (ROOT / "config/hyprland/hyprland.lua").read_text(encoding="utf-8")
    required_hyprland_settings = (
        'kb_layout  = "us"',
        'kb_variant = "intl"',
        "numlock_by_default = true",
        'hl.bind("Print"',
        "XF86AudioRaiseVolume",
        "volumeController",
        "monitor_auto.py",
        'hl.on("hyprland.start"',
        "scripts/session/startup.py",
        'hl.env("GDK_BACKEND", "wayland,x11")',
        'hl.env("SDL_VIDEO_DRIVER", "wayland,x11")',
        'hl.env("SDL_VIDEO_WAYLAND_MODE_EMULATION", "1")',
        'hl.env("SDL_VIDEO_WAYLAND_SCALE_TO_DISPLAY", "1")',
    )
    missing_settings = [item for item in required_hyprland_settings if item not in hyprland]
    if missing_settings:
        raise ValueError("Hyprland defaults, keybindings or session startup hooks are incomplete: " + ", ".join(missing_settings))

    storage_helper = (ROOT / "scripts/install/discover-data-disks.py").read_text(encoding="utf-8")
    if "PROTECTED_DEVICE_MODEL_TOKENS" in storage_helper or "OWNER_MOUNT_PREFERENCES" in storage_helper:
        raise ValueError("automatic storage discovery must not exclude disks by model or require a special mount allowlist")
    if "os.fchmod(stream.fileno(), stat.S_IMODE(original_metadata.st_mode))" not in storage_helper:
        raise ValueError("atomic fstab replacement must preserve the original file mode")
    if "os.fchown(stream.fileno(), original_metadata.st_uid, original_metadata.st_gid)" not in storage_helper:
        raise ValueError("atomic fstab replacement must preserve the original file ownership")
    if "return \",\".join(common), 0" not in storage_helper:
        raise ValueError("automatic data mounts must not schedule filesystem checks or repairs")
    return packages


if __name__ == "__main__":
    try:
        packages = validate()
    except (OSError, ValueError, tomllib.TOMLDecodeError) as exc:
        print(f"VALIDATION FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1)
    print(f"VALIDATION PASSED: {len(packages)} unique base packages; single fixed workstation application set, TOML and safety defaults are valid.")
