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

    def test_unified_installer_dry_run_is_plan_only(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            fake_bin = Path(temp_dir) / "bin"
            fake_bin.mkdir()
            fake_sudo = fake_bin / "sudo"
            fake_sudo.write_text("#!/usr/bin/env bash\nexec \"$@\"\n", encoding="utf-8")
            fake_sudo.chmod(0o755)
            env = {
                **os.environ,
                "PATH": str(fake_bin) + os.pathsep + os.environ.get("PATH", ""),
                "HOME": temp_dir,
            }
            result = subprocess.run(
                ["bash", str(ROOT / "install.sh"), "--dry-run"],
                check=False,
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("PLAN ONLY", result.stdout)
            self.assertIn("install-base.sh", result.stdout)

    def test_nested_hyprland_dry_run_does_not_launch_compositor(self):
        result = subprocess.run(
            ["bash", str(ROOT / "scripts" / "host" / "test-nested-hyprland.sh"), "--dry-run"],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PLAN ONLY", result.stdout)
        self.assertIn("parent compositor", result.stdout.lower())

    def test_nested_hyprland_workflow_is_isolated_from_parent(self):
        script = (ROOT / "scripts" / "host" / "test-nested-hyprland.sh").read_text(encoding="utf-8")
        self.assertIn("HYPRLAND_NO_SD_VARS=1", script)
        self.assertIn("XDG_CONFIG_HOME=\"$WORK/config\"", script)
        self.assertIn("XDG_RUNTIME_DIR=\"$WORK/runtime\"", script)
        self.assertIn("parent_check", script)
        self.assertIn('kill -TERM "$NESTED_PID"', script)
        self.assertNotIn("pkill", script)
        self.assertNotIn("killall", script)


if __name__ == "__main__":
    unittest.main()
