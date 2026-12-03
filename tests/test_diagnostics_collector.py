import importlib.util
import subprocess
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/maintenance/collect-diagnostics.py"
SPEC = importlib.util.spec_from_file_location("collect_diagnostics", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class DiagnosticsCollectorTests(unittest.TestCase):
    def test_command_allowlist_is_fixed_and_shell_free(self):
        self.assertEqual(
            MODULE.COMMANDS,
            (
                ("Kernel", ("uname", "-sr")),
                ("Installed packages", ("pacman", "-Q")),
                ("Failed system services", ("systemctl", "--failed", "--no-legend", "--plain")),
            ),
        )
        self.assertTrue(all(isinstance(command, tuple) for _, command in MODULE.COMMANDS))

    def test_fixed_command_uses_minimal_environment_and_bounded_timeout(self):
        result = SimpleNamespace(stdout="Linux 6.12\n", returncode=0)
        with mock.patch.object(MODULE.subprocess, "run", return_value=result) as run:
            output = MODULE.run_fixed_command(("uname", "-sr"))
        self.assertEqual(output, "Linux 6.12\n")
        args, kwargs = run.call_args
        self.assertEqual(args[0], ["uname", "-sr"])
        self.assertIs(kwargs["shell"], False)
        self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
        self.assertEqual(kwargs["timeout"], MODULE.TIMEOUT_SECONDS)
        self.assertEqual(kwargs["env"], {"PATH": "/usr/bin:/bin", "LC_ALL": "C"})
        self.assertNotIn("HOME", kwargs["env"])

    def test_command_failures_and_timeouts_are_bounded(self):
        with mock.patch.object(
            MODULE.subprocess, "run",
            return_value=SimpleNamespace(stdout="missing\n", returncode=127),
        ):
            self.assertIn("[command exited 127]", MODULE.run_fixed_command(("pacman", "-Q")))
        with mock.patch.object(
            MODULE.subprocess, "run",
            side_effect=subprocess.TimeoutExpired(["pacman", "-Q"], 8),
        ):
            self.assertEqual(MODULE.run_fixed_command(("pacman", "-Q")), "[timed out; omitted]\n")
        with mock.patch.object(
            MODULE.subprocess, "run", side_effect=FileNotFoundError,
        ):
            self.assertEqual(MODULE.run_fixed_command(("pacman", "-Q")), "[not installed: pacman]\n")

    def test_output_is_truncated(self):
        large = "x" * (MODULE.MAX_OUTPUT_BYTES + 100)
        with mock.patch.object(
            MODULE.subprocess, "run",
            return_value=SimpleNamespace(stdout=large, returncode=0),
        ):
            output = MODULE.run_fixed_command(("pacman", "-Q"))
        self.assertLessEqual(len(output.encode("utf-8")), MODULE.MAX_OUTPUT_BYTES + 64)
        self.assertIn("[output truncated]", output)

    def test_collect_uses_only_allowlisted_commands_and_redacts_output(self):
        with mock.patch.object(MODULE, "run_fixed_command", side_effect=[
            "Linux 6.12\n",
            "bash 5.2-1\npassword=supersecret\n",
            "0 loaded units listed.\n",
        ]) as run:
            report = MODULE.collect()
        self.assertEqual(
            [call.args[0] for call in run.call_args_list],
            [command for _, command in MODULE.COMMANDS],
        )
        self.assertIn("bash 5.2-1", report)
        self.assertNotIn("supersecret", report)
        self.assertIn("<SECRET_REDACTED>", report)
        self.assertIn("Review this report before sharing", report)
        self.assertIn("not uploaded or saved automatically", report)

    def test_collector_has_no_filesystem_or_network_output_path(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertNotIn("requests.", source)
        self.assertNotIn("urllib.", source)
        self.assertNotIn("open(", source)
        self.assertNotIn("write_text(", source)
        self.assertNotIn("mkdir(", source)
        self.assertNotIn("/mnt/storage", source)


if __name__ == "__main__":
    unittest.main()
