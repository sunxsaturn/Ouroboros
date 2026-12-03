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

    def test_sddm_wallpaper_helper_acl_dependency_is_in_base_manifest(self):
        packages = validate_manifest.read_packages(ROOT / "manifests" / "base.txt")
        self.assertIn("acl", packages)

    def test_streamed_install_entry_bootstraps_full_repository(self):
        installer = (ROOT / "install.sh").read_text(encoding="utf-8")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn('SOURCE_PATH="${BASH_SOURCE[0]:-}"', installer)
        self.assertIn('if [[ -z "$ROOT" || ! -f "$ROOT/manifests/base.txt"', installer)
        self.assertIn('https://github.com/sunxsaturn/ouroboros.git', installer)
        self.assertIn('git clone --depth 1 --branch main', installer)
        self.assertIn('bash "$WORK_DIR/source/install.sh" "$@"', installer)
        self.assertIn('curl -fsSL https://raw.githubusercontent.com/sunxsaturn/ouroboros/main/install.sh | bash', readme)

    def test_installer_defaults_to_guided_install_with_optional_preview(self):
        installer = (ROOT / "install.sh").read_text(encoding="utf-8")
        self.assertIn('MODE="--apply"', installer)
        self.assertIn('if [[ "$MODE" == "--dry-run" ]]; then', installer)
        self.assertIn('read -r -p "Continue? [y/N] " answer', installer)
        self.assertIn('Usage: bash install.sh [--dry-run]', installer)

    def test_single_installer_preflights_every_deployed_application_bundle(self):
        installer = (ROOT / "install.sh").read_text(encoding="utf-8")
        dry_run = installer.split('if [[ "$MODE" == "--dry-run" ]]', 1)[1].split("\nfi", 1)[0]
        self.assertIn("run_complete_preflight", dry_run)
        self.assertIn("run_complete_preflight", installer.split("# Validate every package", 1)[1])
        for command in (
            'python "$ROOT/scripts/install/deploy-control-center.py" --dry-run',
            'python "$ROOT/scripts/install/deploy-settings.py" --dry-run',
            'bash "$ROOT/scripts/install/install-sddm-helper.sh" --dry-run',
            'bash "$ROOT/scripts/install/deploy-hyprland-config.sh" --dry-run',
        ):
            self.assertIn(command, installer)
        for required in (
            "scripts/power_menu/app.py", "scripts/wallpaper/app.py",
            "scripts/settings/keybindings.py", "systemd/user/arch-hyprland-wallpaper.timer",
            "scripts/control_center/app.py", "config/hyprland/hyprland.lua",
        ):
            self.assertIn(required, installer)

    def test_control_center_uses_official_fixed_base_dependencies(self):
        packages = validate_manifest.read_packages(ROOT / "manifests" / "base.txt")
        self.assertIn("gtk4", packages)
        self.assertIn("python-gobject", packages)

    def test_safety_defaults(self):
        packages = validate_manifest.validate()
        config = tomllib.loads((ROOT / "config" / "desktop.toml").read_text(encoding="utf-8"))
        self.assertEqual(config["desktop"]["name"], "Ouroboros")
        self.assertEqual(config["desktop"]["release_channel"], "stable")
        self.assertIn("/mnt/storage", config["storage"]["protected_paths"])
        self.assertFalse(config["session"]["automatic_screen_off"])
        self.assertFalse(config["session"]["inactivity_lock"])
        self.assertEqual(config["keyboard"]["variant"], "intl")
        self.assertEqual(config["storage"]["manifest"], "manifests/storage-mounts.local.tsv")
        self.assertEqual(
            config["display"]["mode_policy"],
            "highest-resolution-then-highest-refresh-at-that-resolution",
        )
        self.assertEqual(
            config["display"]["selection_timing"],
            "hyprland-start-after-mode-enumeration",
        )
        self.assertEqual(config["display"]["connector_policy"], "runtime-detected")
        self.assertEqual(config["display"]["fallback_mode"], "preferred")
        self.assertIn("hyprland", packages)
        self.assertIn("ethtool", packages)
        self.assertEqual(config["storage"]["automatic_mounting"], "explicit-uuid-allowlist")

    def test_storage_allowlist_is_machine_local_and_ignored(self):
        gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("manifests/storage-mounts.local.tsv", gitignore)
        example = ROOT / "manifests" / "storage-mounts.tsv.example"
        self.assertTrue(example.is_file())
        content = example.read_text(encoding="utf-8")
        self.assertIn("/mnt/data-disk", content)

    def test_storage_installer_dry_run_does_not_disclose_machine_identifiers(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            manifest = Path(temp_dir) / "storage.tsv"
            private_uuid = "11111111-2222-4333-8444-555555555555"
            private_target = "/mnt/private-data"
            manifest.write_text(
                f"{private_uuid}\t{private_target}\text4\tdefaults,nofail\n",
                encoding="utf-8",
            )
            env = {**os.environ, "OUROBOROS_STORAGE_MANIFEST": str(manifest)}
            result = subprocess.run(
                ["bash", str(ROOT / "scripts" / "install" / "mount-data-disks.sh"), "--dry-run"],
                check=False, capture_output=True, text=True, env=env,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("PLAN ONLY", result.stdout)
            self.assertIn("private identifiers and mount paths withheld", result.stdout)
            self.assertNotIn(private_uuid, result.stdout + result.stderr)
            self.assertNotIn(private_target, result.stdout + result.stderr)

    def test_storage_installer_without_local_allowlist_is_safe_noop(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            env = {**os.environ, "OUROBOROS_STORAGE_MANIFEST": str(Path(temp_dir) / "absent.tsv")}
            result = subprocess.run(
                ["bash", str(ROOT / "scripts" / "install" / "mount-data-disks.sh"), "--dry-run"],
                check=False, capture_output=True, text=True, env=env,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("no disks will be inspected or changed", result.stdout)

    def test_storage_installer_rejects_manifest_under_protected_path_before_reading(self):
        env = {**os.environ, "OUROBOROS_STORAGE_MANIFEST": "/mnt/storage/never-open-this.tsv"}
        result = subprocess.run(
            ["bash", str(ROOT / "scripts" / "install" / "mount-data-disks.sh"), "--dry-run"],
            check=False, capture_output=True, text=True, env=env,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("protected /mnt/storage", result.stderr)

    def test_storage_installer_rejects_symlinked_manifest_parent(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            redirect = Path(temp_dir) / "protected-link"
            redirect.symlink_to("/mnt/storage", target_is_directory=True)
            manifest = redirect / "never-open-this.tsv"
            env = {**os.environ, "OUROBOROS_STORAGE_MANIFEST": str(manifest)}
            result = subprocess.run(
                ["bash", str(ROOT / "scripts" / "install" / "mount-data-disks.sh"), "--dry-run"],
                check=False, capture_output=True, text=True, env=env,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("symlink components", result.stderr)

    def test_storage_installer_rejects_dotdot_manifest_path(self):
        env = {**os.environ, "OUROBOROS_STORAGE_MANIFEST": "/tmp/../mnt/storage/never-open-this.tsv"}
        result = subprocess.run(
            ["bash", str(ROOT / "scripts" / "install" / "mount-data-disks.sh"), "--dry-run"],
            check=False, capture_output=True, text=True, env=env,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("dot component", result.stderr)

    def test_storage_installer_rejects_dot_mount_target(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            manifest = Path(temp_dir) / "storage.tsv"
            manifest.write_text(
                "11111111-2222-4333-8444-555555555555\t/mnt/..\text4\tdefaults,nofail\n",
                encoding="utf-8",
            )
            env = {**os.environ, "OUROBOROS_STORAGE_MANIFEST": str(manifest)}
            result = subprocess.run(
                ["bash", str(ROOT / "scripts" / "install" / "mount-data-disks.sh"), "--dry-run"],
                check=False, capture_output=True, text=True, env=env,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("protected or unsupported mount target", result.stderr)

    def test_storage_installer_rejects_protected_target(self):
        script = (ROOT / "scripts" / "install" / "mount-data-disks.sh").read_text(encoding="utf-8")
        self.assertIn('"$target" == /mnt/storage', script)
        self.assertIn("^/mnt/[^/]+$", script)
        self.assertIn("mount target is not empty", script)
        self.assertIn('"$target_name" == "." || "$target_name" == ".."', script)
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

    def test_lua_is_the_only_deployed_hyprland_config(self):
        deploy = (ROOT / "scripts" / "install" / "deploy-hyprland-config.sh").read_text(encoding="utf-8")
        transaction = (ROOT / "scripts" / "maintenance" / "config-deploy-transaction.py").read_text(encoding="utf-8")
        self.assertIn('SOURCE_FILE="$ROOT/config/hyprland/hyprland.lua"', deploy)
        self.assertIn('DEST_FILE="$DEST_DIR/hyprland.lua"', deploy)
        self.assertIn('CONFIG_RELATIVE = Path(".config/hypr/hyprland.lua")', transaction)
        self.assertIn('SOURCE_RELATIVE = Path("config/hyprland/hyprland.lua")', transaction)
        lua = (ROOT / "config" / "hyprland" / "hyprland.lua").read_text(encoding="utf-8")
        self.assertIn('output   = ""', lua)
        self.assertIn('mode     = "preferred"', lua)
        self.assertIn("monitor_auto.py", lua)
        settings_deploy = (ROOT / "scripts" / "install" / "deploy-settings.py").read_text(encoding="utf-8")
        self.assertIn('"scripts/settings/monitor_auto.py"', settings_deploy)
        installer = (ROOT / "install.sh").read_text(encoding="utf-8")
        self.assertIn("scripts/settings/monitor_auto.py", installer)
        for obsolete in ("hyprland.conf", "input.conf", "monitors.conf"):
            self.assertFalse((ROOT / "config" / "hyprland" / obsolete).exists())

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

    def test_unified_installer_uses_journalled_project_transaction(self):
        installer = (ROOT / "install.sh").read_text(encoding="utf-8")
        helper = "scripts/maintenance/project-update-transaction.py"
        self.assertIn(helper, installer)
        self.assertIn('python "$ROOT/scripts/maintenance/project-update-transaction.py" --apply', installer)
        self.assertNotIn("--profile", installer)
        transaction = (ROOT / "scripts" / "maintenance" / "project-update-transaction.py").read_text(encoding="utf-8")
        self.assertIn('"hyprland_config_deployment"', transaction)
        self.assertIn('str(project_root / "scripts/maintenance/config-deploy-transaction.py"), "--apply"', transaction)
        self.assertIn('python "$ROOT/scripts/maintenance/project-update-transaction.py"', installer)
        self.assertNotIn('parser.add_argument("--profile"', transaction)

    def test_unified_installer_captures_package_inventory_before_upgrades(self):
        installer = (ROOT / "install.sh").read_text(encoding="utf-8")
        transaction = (ROOT / "scripts" / "maintenance" / "project-update-transaction.py").read_text(encoding="utf-8")
        self.assertIn("scripts/maintenance/package-inventory.py", installer.split("for required in", 1)[1].split("; do", 1)[0])
        self.assertIn("PACKAGES.collect_inventory()", transaction)
        self.assertIn("PACKAGES.write_inventory(inventory)", transaction)
        self.assertIn('"pre_change_package_inventory"', transaction)

    def test_base_installer_dry_run_is_unprivileged_and_plan_only(self):
        result = subprocess.run(
            ["bash", str(ROOT / "scripts" / "install" / "install-base.sh"), "--dry-run"],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PLAN ONLY", result.stdout)
        self.assertIn("Target packages", result.stdout)

    def test_base_installer_rejects_unapproved_repositories_before_pacman_apply(self):
        script = (ROOT / "scripts" / "install" / "install-base.sh").read_text(encoding="utf-8")
        self.assertIn('pacman-conf --repo-list', script)
        self.assertIn('non-approved Pacman repository is enabled', script)
        self.assertIn('pacman -Qm', script)
        self.assertLess(script.index('non-approved Pacman repository is enabled'),
                        script.index('pacman -Syu --needed'))

    def test_unified_installer_dry_run_does_not_invoke_sudo(self):
        installer = (ROOT / "install.sh").read_text(encoding="utf-8")
        dry_run = installer.split('if [[ "$MODE" == "--dry-run" ]]', 1)[1].split("\nfi", 1)[0]
        preflight = installer.split("run_complete_preflight() {", 1)[1].split("\n}", 1)[0]
        self.assertIn("run_complete_preflight", dry_run)
        self.assertIn('bash "$ROOT/scripts/install/install-base.sh" --dry-run', preflight)
        self.assertNotIn("sudo ", dry_run + preflight)
        self.assertIn('if [[ "$MODE" == "--apply" ]] && ! command -v sudo', installer)



    def test_hyprland_deploy_contains_protected_storage_guard(self):
        script = (ROOT / "scripts" / "install" / "deploy-hyprland-config.sh").read_text(encoding="utf-8")
        self.assertIn('RESOLVED_DEST_DIR="$(realpath -m -- "$DEST_DIR")"', script)
        self.assertIn("/mnt/storage|/mnt/storage/*)", script)
        self.assertIn("Refusing: the protected /mnt/storage path", script)


if __name__ == "__main__":
    unittest.main()
