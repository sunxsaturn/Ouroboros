import importlib.util
import os
import stat
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/ci/host_m3_acceptance.py"
SPEC = importlib.util.spec_from_file_location("host_m3_acceptance", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class HostM3AcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def valid_report(self):
        return (
            "ARCH HYPRLAND DESKTOP — LOCAL DIAGNOSTICS\n"
            "===== Operating system =====\nID=arch\n"
            "===== Kernel =====\nLinux 6.12\n"
            "===== Installed packages =====\nbash 5.2-1\n"
            "===== Failed system services =====\n0 loaded units listed.\n"
            "Review this report before sharing.\n"
            "It is not uploaded or saved automatically.\n"
        )

    def valid_inventory(self):
        return {
            "format_version": 1,
            "captured_at": "2026-11-30T00:00:00+00:00",
            "architecture": "x86_64",
            "source": "local-pacman-read-only-queries",
            "package_count": 1,
            "explicit_package_count": 1,
            "foreign_package_count": 0,
            "packages": [{
                "name": "bash",
                "version": "5.2-1",
                "install_reason": "explicit",
                "foreign_to_sync_databases": False,
            }],
        }

    def test_m3_project_update_plan_uses_the_fixed_application_set(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("project_plan = run_read_only(PROJECT_TRANSACTION_SCRIPT)", source)
        self.assertNotIn('run_read_only(PROJECT_TRANSACTION_SCRIPT, "--profile"', source)

    def test_accepts_complete_redacted_diagnostics(self):
        self.assertIsNone(MODULE.validate_diagnostics(self.valid_report()))

    def test_rejects_diagnostics_with_remaining_sensitive_candidate(self):
        with self.assertRaisesRegex(RuntimeError, "redaction candidate"):
            MODULE.validate_diagnostics(self.valid_report() + "mac=aa:bb:cc:dd:ee:ff\n")

    def test_accepts_consistent_read_only_package_inventory(self):
        self.assertIsNone(MODULE.validate_inventory(self.valid_inventory()))

    def test_rejects_duplicate_or_unsorted_package_names(self):
        payload = self.valid_inventory()
        payload["package_count"] = 2
        payload["packages"] = [
            payload["packages"][0],
            {**payload["packages"][0], "name": "aaa"},
        ]
        payload["explicit_package_count"] = 2
        with self.assertRaisesRegex(RuntimeError, "duplicated or unsorted"):
            MODULE.validate_inventory(payload)

    def test_safe_path_rejects_symlinked_parent(self):
        real = self.home / "real"
        real.mkdir()
        (self.home / "linked").symlink_to(real, target_is_directory=True)
        with self.assertRaisesRegex(RuntimeError, "symlink"):
            MODULE.safe_path(self.home, Path("linked/data"))

    def test_private_regular_rejects_broad_permissions(self):
        path = self.home / "record.json"
        path.write_text("{}", encoding="utf-8")
        path.chmod(0o644)
        with self.assertRaisesRegex(RuntimeError, "unsafe permissions"):
            MODULE.read_private_regular(path, 0o600, 1024)

    def test_directory_fingerprint_requires_private_directory_and_files(self):
        directory = self.home / "private"
        directory.mkdir()
        directory.chmod(0o700)
        record = directory / "record.json"
        record.write_text("{}", encoding="utf-8")
        record.chmod(0o600)
        self.assertIsNotNone(MODULE.directory_fingerprint(directory))
        record.chmod(0o644)
        with self.assertRaisesRegex(RuntimeError, "not private"):
            MODULE.directory_fingerprint(directory)


if __name__ == "__main__":
    unittest.main()
