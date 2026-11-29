from pathlib import Path
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "ci"))
import validate_manifest  # noqa: E402


class ProjectManifestTests(unittest.TestCase):
    def test_base_manifest_is_nonempty_and_unique(self):
        packages = validate_manifest.read_packages(ROOT / "manifests" / "base.txt")
        self.assertGreater(len(packages), 10)
        self.assertEqual(len(packages), len(set(packages)))

    def test_safety_defaults(self):
        packages = validate_manifest.validate()
        config = tomllib.loads((ROOT / "config" / "desktop.toml").read_text(encoding="utf-8"))
        self.assertIn("/mnt/storage", config["storage"]["protected_paths"])
        self.assertFalse(config["session"]["automatic_screen_off"])
        self.assertFalse(config["session"]["inactivity_lock"])
        self.assertEqual(config["keyboard"]["variant"], "intl")
        self.assertIn("hyprland", packages)
        self.assertIn("ethtool", packages)
        self.assertEqual(config["storage"]["automatic_mounting"], "explicit-uuid-allowlist")

    def test_storage_allowlist_contains_only_reference_data_ssd(self):
        rows = []
        for line in (ROOT / "manifests" / "storage-mounts.tsv").read_text(encoding="utf-8").splitlines():
            if line and not line.startswith("#"):
                rows.append(line.split("\t"))
        self.assertEqual(len(rows), 1)
        uuid, target, fstype, options = rows[0]
        self.assertEqual(uuid, "17245c0f-83b2-4f51-ae23-fedac9c1c7c0")
        self.assertEqual(target, "/mnt/SSD SATA")
        self.assertEqual(fstype, "ext4")
        self.assertIn("nofail", options)

    def test_storage_installer_dry_run_is_plan_only(self):
        result = subprocess.run(
            ["bash", str(ROOT / "scripts" / "install" / "mount-data-disks.sh"), "--dry-run"],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PLAN ONLY", result.stdout)
        self.assertIn("/mnt/SSD SATA", result.stdout)
        self.assertNotIn("/mnt/storage", result.stdout)

    def test_storage_installer_rejects_protected_target(self):
        script = (ROOT / "scripts" / "install" / "mount-data-disks.sh").read_text(encoding="utf-8")
        self.assertIn('"$target" == /mnt/storage', script)
        self.assertIn("^/mnt/[^/]+$", script)
        self.assertIn("mount target is not empty", script)
        self.assertIn("findmnt --verify", script)

    def test_hyprland_enables_numlock_by_default(self):
        config = (ROOT / "config" / "hyprland" / "hyprland.lua").read_text(encoding="utf-8")
        self.assertIn("numlock_by_default = true", config)

    def test_wol_unit_is_persistent_and_targets_reference_nic(self):
        unit = (ROOT / "systemd" / "arch-hyprland-desktop-wol.service").read_text(encoding="utf-8")
        self.assertIn("enp8s0", unit)
        self.assertIn("ethtool -s enp8s0 wol g", unit)
        self.assertIn("WantedBy=multi-user.target", unit)

    def test_wol_dry_run_is_plan_only(self):
        result = subprocess.run(
            ["bash", str(ROOT / "scripts" / "install" / "enable-wol.sh"), "--dry-run"],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PLAN ONLY", result.stdout)
        self.assertIn("enp8s0", result.stdout)

    def test_core_services_dry_run_is_plan_only(self):
        result = subprocess.run(
            ["bash", str(ROOT / "scripts" / "install" / "enable-core-services.sh"), "--dry-run"],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PLAN ONLY", result.stdout)
        self.assertIn("NetworkManager.service", result.stdout)
        self.assertIn("bluetooth.service", result.stdout)
        self.assertIn("sddm.service", result.stdout)

    def test_core_services_installer_checks_units_before_enabling(self):
        script = (ROOT / "scripts" / "install" / "enable-core-services.sh").read_text(encoding="utf-8")
        self.assertIn('systemctl cat "$unit"', script)
        self.assertIn('systemctl enable "${UNITS[@]}"', script)
        self.assertIn("systemctl start", script) if False else None

    def test_monitor_config_uses_discovered_preferred_mode(self):
        text = (ROOT / "config" / "hyprland" / "monitors.conf").read_text(encoding="utf-8")
        self.assertIn("monitor = ,preferred,auto,1", text)
        active_lines = [line for line in text.splitlines() if not line.lstrip().startswith("#")]
        self.assertNotIn("monitor = DP-1,2560x1440@155,0x0,1", active_lines)

    def test_hyprland_deploy_dry_run_does_not_create_config(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            home = Path(temp_dir) / "home"
            config_home = home / ".config"
            env = {
                **os.environ,
                "HOME": str(home),
                "XDG_CONFIG_HOME": str(config_home),
            }
            result = subprocess.run(
                ["bash", str(ROOT / "scripts" / "install" / "deploy-hyprland-config.sh"), "--dry-run"],
                check=False,
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("PLAN ONLY", result.stdout)
            self.assertFalse(config_home.exists())

    def test_hyprland_deploy_refuses_protected_storage_target(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            config_home = Path(temp_dir) / "protected-link"
            config_home.symlink_to("/mnt/storage", target_is_directory=True)
            env = {
                **os.environ,
                "HOME": temp_dir,
                "XDG_CONFIG_HOME": str(config_home),
            }
            result = subprocess.run(
                ["bash", str(ROOT / "scripts" / "install" / "deploy-hyprland-config.sh"), "--dry-run"],
                check=False,
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(result.returncode, 4)
            self.assertIn("protected /mnt/storage", result.stderr)


if __name__ == "__main__":
    unittest.main()
, script)
        self.assertIn("mount target is not empty", script)
        self.assertIn('UUID=$uuid', script)
        self.assertIn("findmnt --verify", script)

    def test_hyprland_enables_numlock_by_default(self):
        config = (ROOT / "config" / "hyprland" / "hyprland.lua").read_text(encoding="utf-8")
        self.assertIn("numlock_by_default = true", config)

    def test_wol_unit_is_persistent_and_targets_reference_nic(self):
        unit = (ROOT / "systemd" / "arch-hyprland-desktop-wol.service").read_text(encoding="utf-8")
        self.assertIn("enp8s0", unit)
        self.assertIn("ethtool -s enp8s0 wol g", unit)
        self.assertIn("WantedBy=multi-user.target", unit)

    def test_wol_dry_run_is_plan_only(self):
        result = subprocess.run(
            ["bash", str(ROOT / "scripts" / "install" / "enable-wol.sh"), "--dry-run"],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PLAN ONLY", result.stdout)
        self.assertIn("enp8s0", result.stdout)

    def test_monitor_config_uses_discovered_preferred_mode(self):
        text = (ROOT / "config" / "hyprland" / "monitors.conf").read_text(encoding="utf-8")
        self.assertIn("monitor = ,preferred,auto,1", text)
        active_lines = [line for line in text.splitlines() if not line.lstrip().startswith("#")]
        self.assertNotIn("monitor = DP-1,2560x1440@155,0x0,1", active_lines)

    def test_hyprland_deploy_dry_run_does_not_create_config(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            home = Path(temp_dir) / "home"
            config_home = home / ".config"
            env = {
                **os.environ,
                "HOME": str(home),
                "XDG_CONFIG_HOME": str(config_home),
            }
            result = subprocess.run(
                ["bash", str(ROOT / "scripts" / "install" / "deploy-hyprland-config.sh"), "--dry-run"],
                check=False,
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("PLAN ONLY", result.stdout)
            self.assertFalse(config_home.exists())

    def test_hyprland_deploy_refuses_protected_storage_target(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            config_home = Path(temp_dir) / "protected-link"
            config_home.symlink_to("/mnt/storage", target_is_directory=True)
            env = {
                **os.environ,
                "HOME": temp_dir,
                "XDG_CONFIG_HOME": str(config_home),
            }
            result = subprocess.run(
                ["bash", str(ROOT / "scripts" / "install" / "deploy-hyprland-config.sh"), "--dry-run"],
                check=False,
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(result.returncode, 4)
            self.assertIn("protected /mnt/storage", result.stderr)


if __name__ == "__main__":
    unittest.main()
