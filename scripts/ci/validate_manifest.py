#!/usr/bin/env python3
"""Validate project manifests and safety-critical defaults using stdlib only."""
from __future__ import annotations

import re
import sys
import tomllib
from pathlib import Path

sys.dont_write_bytecode = True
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
    config = tomllib.loads(config_path.read_text(encoding="utf-8"))
    application_data = install_applications.load_manifest(ROOT / "manifests/applications.toml")
    if set(application_data) != {"workstation", "packages"}:
        raise ValueError("the manifest must define exactly one fixed workstation application set")
    selected_applications = install_applications.resolve_applications(application_data)
    selected_names = {item["name"] for item in selected_applications}
    if selected_names != set(application_data["packages"]):
        raise ValueError("the fixed workstation set must include every declared application")

    storage = config.get("storage", {})
    if storage.get("protected_paths") != ["/mnt/storage", "/mnt/SSD SATA"]:
        raise ValueError("storage must preserve both protected personal-data mount paths")
    if storage.get("protected_device_models") != ["SA400"]:
        raise ValueError("storage must exclude the owner's Kingston SA400 SSD")
    if storage.get("automatic_mounting") != "all-eligible-unprotected-filesystems":
        raise ValueError("storage must discover all eligible unprotected data filesystems automatically")
    if storage.get("boot_persistence") != "etc-fstab-nofail":
        raise ValueError("automatic data mounts must use persistent nofail fstab entries")
    storage_script_path = ROOT / "scripts/install/discover-data-disks.py"
    if not storage_script_path.is_file():
        raise ValueError("automatic data-volume discovery helper is required")
    storage_script = storage_script_path.read_text(encoding="utf-8")
    if 'PROTECTED_MOUNT_NAMES = ("storage", "SSD SATA")' not in storage_script:
        raise ValueError("storage helper must exclude both protected personal-data mount paths")
    if 'PROTECTED_DEVICE_MODEL_TOKENS = ("SA400",)' not in storage_script:
        raise ValueError("storage helper must exclude Kingston SA400 SSD devices")
    destructive_commands = re.compile(
        r"(?m)^\s*(?:sudo\s+)?(?:mkfs(?:\.\w+)?|wipefs|parted|fdisk|sgdisk|sfdisk|"
        r"fsck(?:\.\w+)?|e2fsck|ntfsfix)\b"
    )
    for relative in ("install.sh", "scripts/install/discover-data-disks.py", "scripts/install/mount-data-disks.sh"):
        source = (ROOT / relative).read_text(encoding="utf-8")
        if destructive_commands.search(source):
            raise ValueError(f"destructive disk command is forbidden in {relative}")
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
        "scripts/settings/keybindings.py",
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

    hyprland = (ROOT / "config/hyprland/hyprland.lua").read_text(encoding="utf-8")
    required_hyprland_settings = (
        'kb_layout  = "us"',
        'kb_variant = "intl"',
        "numlock_by_default = true",
        'hl.bind("Print"',
        "XF86AudioRaiseVolume",
        "monitor_auto.py",
        'hl.on("hyprland.start"',
        "scripts/session/startup.py",
    )
    missing_settings = [item for item in required_hyprland_settings if item not in hyprland]
    if missing_settings:
        raise ValueError("Hyprland defaults, keybindings or session startup hooks are incomplete: " + ", ".join(missing_settings))

    storage_helper = (ROOT / "scripts/install/discover-data-disks.py").read_text(encoding="utf-8")
    if 'PROTECTED_DEVICE_MODEL_TOKENS = ("SA400",)' not in storage_helper or 'PROTECTED_MOUNT_NAME = "storage"' not in storage_helper:
        raise ValueError("automatic storage discovery does not enforce the protected Kingston SSD and /mnt/storage boundaries")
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
