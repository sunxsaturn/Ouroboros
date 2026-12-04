from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "ci" / "reconfigure-physical-runner.sh"


class PhysicalRunnerReconfigurationTests(unittest.TestCase):
    def test_runner_setup_script_has_valid_bash_syntax(self):
        result = subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_registration_token_is_short_lived_and_download_is_verified(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("/actions/runners/registration-token", source)
        self.assertIn('REPO_NAME="Ouroboros"', source)
        self.assertIn("sha256sum --check --status", source)
        self.assertIn("unset REG_TOKEN", source)
        self.assertIn("/proc/sys/kernel/hostname", source)
        self.assertNotIn('hostname -s', source)
        self.assertGreaterEqual(source.count('cd "$RUNNER_DIR"'), 2)

    def test_runner_service_recovery_is_resume_only_and_sandboxed(self):
        helper = ROOT / "scripts" / "ci" / "complete-physical-runner-service.sh"
        result = subprocess.run(["bash", "-n", str(helper)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        source = helper.read_text(encoding="utf-8")
        for setting in (
            'RUNNER_USER="arch-hyprland-ci"',
            'RUNNER_DIR="/opt/arch-hyprland-desktop-runner"',
            '[[ -f "$RUNNER_DIR/.runner" && -f "$RUNNER_DIR/.credentials" ]]',
            'cd "$RUNNER_DIR"',
            './svc.sh install "$RUNNER_USER"',
            'encoding="utf-8-sig"',
            'data.get("gitHubUrl", "")',
            'REPO_NAME="Ouroboros"',
            'LEGACY_REPO_URL="https://github.com/$REPO_OWNER/arch-hyprland-desktop"',
            'NoNewPrivileges=true',
            'PrivateDevices=true',
            'PrivateTmp=true',
            'ProtectSystem=strict',
            'ProtectHome=true',
            'CapabilityBoundingSet=',
            'InaccessiblePaths=-/mnt/storage',
            'without creating a new token',
        ):
            with self.subTest(setting=setting):
                self.assertIn(setting, source)
        self.assertNotIn('data.get("serverUrl", "")', source)
        self.assertNotIn('/actions/runners/registration-token', source)
        self.assertNotIn('config.sh --unattended', source)
        self.assertNotIn('rm -rf', source)

    def test_runner_has_restricted_identity_and_systemd_sandbox(self):
        source = SCRIPT.read_text(encoding="utf-8")
        for setting in (
            'RUNNER_USER="arch-hyprland-ci"',
            "/usr/bin/nologin",
            "NoNewPrivileges=true",
            "PrivateDevices=true",
            "PrivateTmp=true",
            "ProtectSystem=strict",
            "ProtectHome=true",
            "CapabilityBoundingSet=",
            "AmbientCapabilities=",
            "InaccessiblePaths=-/mnt/storage",
            "--labels arch-headless",
            "actual_inaccessible_paths",
            "actual_capabilities",
            "actual_runner_groups",
        ):
            with self.subTest(setting=setting):
                self.assertIn(setting, source)
        self.assertNotIn("usermod -aG wheel", source)
        self.assertNotIn("NOPASSWD", source)


if __name__ == "__main__":
    unittest.main()
