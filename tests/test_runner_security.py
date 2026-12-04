from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
PHYSICAL_WORKFLOW = ROOT / ".github" / "workflows" / "physical-ci.yml"
RUNNER_SETUP = ROOT / "scripts" / "runner" / "setup-arch-runner.sh"
RUNTIME_ACCEPTANCE = ROOT / "scripts" / "ci" / "host_runtime_acceptance.py"


class SelfHostedRunnerSecurityTests(unittest.TestCase):
    def test_physical_runner_never_receives_pull_request_workflows(self):
        workflow = PHYSICAL_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("branches: [main]", workflow)
        self.assertNotIn("pull_request:", workflow)
        self.assertIn("if: github.ref == 'refs/heads/main'", workflow)
        self.assertIn("arch-desktop", workflow)
        self.assertIn("persist-credentials: false", workflow)
        self.assertIn("contents: read", workflow)

    def test_runner_setup_is_unprivileged_and_verifies_official_archive(self):
        script = RUNNER_SETUP.read_text(encoding="utf-8")
        self.assertIn('[[ $EUID -ne 0 ]]', script)
        # The setup script is commonly streamed via curl | bash. Never replace
        # Bash's script-input descriptor with /dev/tty; attach the terminal only
        # to the individual commands that need interactive input.
        self.assertNotIn("exec </dev/tty", script)
        self.assertIn("sudo pacman -S --needed github-cli </dev/tty", script)
        self.assertIn("--scopes repo </dev/tty", script)
        self.assertIn("sha256sum --check --status", script)
        self.assertIn("actions/runners/registration-token", script)
        self.assertIn("UMask=0077", script)
        self.assertIn("NoNewPrivileges=yes", script)
        self.assertNotIn("CapabilityBoundingSet=", script)
        self.assertIn("User services cannot safely change the capability bounding set", script)
        self.assertIn("RestrictSUIDSGID=yes", script)
        self.assertIn("LockPersonality=yes", script)
        self.assertIn("RestrictRealtime=yes", script)
        self.assertIn("RestrictNamespaces=yes", script)
        self.assertIn("SystemCallArchitectures=native", script)
        self.assertIn('systemd-analyze --user verify "$SERVICE_FILE"', script)
        self.assertIn('mv -f -- "$SERVICE_TMP" "$SERVICE_FILE"', script)
        self.assertIn("WantedBy=graphical-session.target", script)
        self.assertIn("systemctl --user is-active --quiet graphical-session.target", script)
        self.assertIn("systemctl --user is-active --quiet ouroboros-github-runner.service", script)
        self.assertIn("user_systemctl enable ouroboros-github-runner.service", script)
        self.assertIn("user_systemctl restart ouroboros-github-runner.service", script)
        self.assertNotIn("user_systemctl enable --now", script)
        self.assertIn('GH_CONFIG_DIR="$STAGING/gh-auth"', script)
        self.assertIn('rm -rf -- "$GH_CONFIG_DIR"', script)
        self.assertIn('ldd "$STAGING/bin/Runner.Listener"', script)
        self.assertIn("stat -c '%a'", script)
        self.assertNotIn("sudo systemctl", script)
        self.assertNotIn("sudo ./run.sh", script)

    def test_runner_setup_reads_sha256_from_official_release_asset_metadata(self):
        script = RUNNER_SETUP.read_text(encoding="utf-8")
        prefix = 'RELEASE_INFO="$(python - "$META" <<\'PY\'\n'
        self.assertIn(prefix, script)
        parser_start = script.index(prefix) + len(prefix)
        parser_end = script.index("\nPY\n)", parser_start)
        parser_source = script[parser_start:parser_end]

        version = "2.338.2"
        archive = f"actions-runner-linux-x64-{version}.tar.gz"
        digest = "a" * 64
        metadata = {
            "tag_name": f"v{version}",
            "draft": False,
            "prerelease": False,
            "body": "",
            "assets": [{
                "name": archive,
                "browser_download_url": (
                    f"https://github.com/actions/runner/releases/download/v{version}/{archive}"
                ),
                "digest": f"sha256:{digest}",
            }],
        }
        with tempfile.TemporaryDirectory() as directory:
            metadata_path = Path(directory) / "release.json"
            metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-", str(metadata_path)],
                input=parser_source,
                text=True,
                capture_output=True,
                check=False,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), f"{version} {archive} {digest}")

    def test_runner_setup_failure_reports_the_current_stage_once(self):
        script = RUNNER_SETUP.read_text(encoding="utf-8")
        self.assertIn("trap - ERR", script)
        self.assertIn("Runner setup stopped during: %s", script)

    def test_runner_setup_host_name_does_not_require_hostname_command(self):
        script = RUNNER_SETUP.read_text(encoding="utf-8")
        self.assertNotIn('$(hostname', script)
        self.assertNotIn("hostname | tr", script)
        start = script.index("runner_host_name() {")
        end = script.index("\n}\n", start) + 2
        helper = script[start:end]
        result = subprocess.run(
            ["/usr/bin/bash", "-c", helper + "\nrunner_host_name 'sun / desk*'"],
            env={"PATH": "/nonexistent"},
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "sun---desk-")
        self.assertLessEqual(len(result.stdout), 32)
        self.assertRegex(result.stdout, r"^[A-Za-z0-9_.-]+$")

    def test_runner_error_trap_suppresses_duplicate_subshell_reports(self):
        script = RUNNER_SETUP.read_text(encoding="utf-8")
        self.assertIn("if (( BASH_SUBSHELL > 0 )); then", script)

    def test_runner_setup_has_visible_stages_and_bounded_waits(self):
        script = RUNNER_SETUP.read_text(encoding="utf-8")
        self.assertIn("trap on_error ERR", script)
        self.assertIn("CURRENT_STAGE", script)
        self.assertIn("run_limited()", script)
        self.assertIn('printf \'%s (timeout: %ss)\\n\' "$description" "$seconds" >&2', script)
        self.assertIn("timeout --foreground --signal=TERM --kill-after=10", script)
        self.assertIn("--connect-timeout 15 --max-time 180", script)
        self.assertIn("--progress-bar", script)
        self.assertIn("Waiting up to four minutes for browser authentication", script)
        self.assertIn("Registering runner", script)

    def test_physical_runtime_acceptance_is_present_and_read_only(self):
        script = RUNTIME_ACCEPTANCE.read_text(encoding="utf-8")
        self.assertIn("arch-hyprland-waybar.service", script)
        self.assertIn("pipewire.service", script)
        self.assertIn("wireplumber.service", script)
        self.assertIn("monitor", script)
        self.assertIn("wpctl", script)
        self.assertIn("engine.scan_folder", script)
        self.assertNotIn('["sudo"', script)
        self.assertNotIn('["mount"', script)
        self.assertNotIn('["mkfs', script)


if __name__ == "__main__":
    unittest.main()
