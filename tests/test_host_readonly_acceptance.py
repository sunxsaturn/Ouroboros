import importlib.util
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/ci/host_readonly_acceptance.py"
SPEC = importlib.util.spec_from_file_location("host_readonly_acceptance", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class HostReadonlyAcceptanceTests(unittest.TestCase):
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
            "captured_at": "2026-11-29T00:00:00+00:00",
            "architecture": "x86_64",
            "source": "local-pacman-read-only-queries",
            "package_count": 2,
            "explicit_package_count": 1,
            "foreign_package_count": 1,
            "packages": [
                {
                    "name": "bash",
                    "version": "5.2-1",
                    "install_reason": "explicit",
                    "foreign_to_sync_databases": False,
                },
                {
                    "name": "vim",
                    "version": "9.1-1",
                    "install_reason": "dependency",
                    "foreign_to_sync_databases": True,
                },
            ],
        }

    def create_inventory(self, directory_mode=0o700, file_mode=0o600):
        directory = self.home / MODULE.INVENTORY_RELATIVE
        directory.mkdir(parents=True)
        directory.chmod(directory_mode)
        path = directory / "pacman-20261129T000000.123456Z.json"
        path.write_text(json.dumps(self.valid_inventory()), encoding="utf-8")
        path.chmod(file_mode)
        return path

    def test_accepts_complete_redacted_diagnostics_report(self):
        self.assertIsNone(MODULE.validate_diagnostics(self.valid_report()))

    def test_rejects_missing_diagnostics_section(self):
        report = self.valid_report().replace("===== Kernel =====\nLinux 6.12\n", "")
        with self.assertRaisesRegex(RuntimeError, "missing a required section"):
            MODULE.validate_diagnostics(report)

    def test_rejects_report_with_remaining_redaction_candidate(self):
        report = self.valid_report() + "private=aa:bb:cc:dd:ee:ff\n"
        with self.assertRaisesRegex(RuntimeError, "redaction candidate"):
            MODULE.validate_diagnostics(report)

    def test_accepts_private_consistent_inventory(self):
        path = self.create_inventory()
        result = MODULE.validate_inventory_file(path, self.home)
        self.assertEqual(result["package_count"], 2)

    def test_rejects_inventory_directory_with_broad_permissions(self):
        path = self.create_inventory(directory_mode=0o755)
        with self.assertRaisesRegex(RuntimeError, "directory is not private"):
            MODULE.validate_inventory_file(path, self.home)

    def test_rejects_inventory_file_with_broad_permissions(self):
        path = self.create_inventory(file_mode=0o644)
        with self.assertRaisesRegex(RuntimeError, "file is not private"):
            MODULE.validate_inventory_file(path, self.home)

    def test_rejects_inconsistent_package_counts(self):
        path = self.create_inventory()
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["explicit_package_count"] = 2
        path.write_text(json.dumps(payload), encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "explicit-package count"):
            MODULE.validate_inventory_file(path, self.home)

    def test_inventory_scan_rejects_symlinked_destination(self):
        real = self.home / "external"
        real.mkdir()
        parent = self.home / ".local/share/arch-hyprland-desktop"
        parent.mkdir(parents=True)
        (parent / "inventories").symlink_to(real, target_is_directory=True)
        with self.assertRaisesRegex(RuntimeError, "symlink"):
            MODULE.inventory_entries(self.home)


if __name__ == "__main__":
    unittest.main()
