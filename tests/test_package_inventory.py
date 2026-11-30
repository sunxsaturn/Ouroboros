import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/maintenance/package-inventory.py"
SPEC = importlib.util.spec_from_file_location("package_inventory", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class PackageInventoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_collects_read_only_package_metadata(self):
        results = [
            SimpleNamespace(stdout="bash 5.2-1\nlinux 6.12-1\nvim 9.1-1\n"),
            SimpleNamespace(stdout="bash\nvim\n"),
            SimpleNamespace(stdout="vim 9.1-1\n", stderr="", returncode=0),
        ]
        with mock.patch.object(MODULE.subprocess, "run", side_effect=results) as run:
            inventory = MODULE.collect_inventory()
        self.assertEqual(run.call_count, 3)
        self.assertEqual(
            [call.args[0] for call in run.call_args_list],
            [["pacman", "-Q"], ["pacman", "-Qqe"], ["pacman", "-Qm"]],
        )
        self.assertTrue(all(call.kwargs["check"] for call in run.call_args_list[:2]))
        self.assertFalse(run.call_args_list[2].kwargs["check"])
        self.assertTrue(all(call.kwargs["capture_output"] for call in run.call_args_list))
        self.assertEqual(inventory["package_count"], 3)
        self.assertEqual(inventory["explicit_package_count"], 2)
        self.assertEqual(inventory["foreign_package_count"], 1)
        packages = {item["name"]: item for item in inventory["packages"]}
        self.assertEqual(packages["bash"]["install_reason"], "explicit")
        self.assertEqual(packages["linux"]["install_reason"], "dependency")
        self.assertTrue(packages["vim"]["foreign_to_sync_databases"])
        self.assertEqual(inventory["source"], "local-pacman-read-only-queries")

    def test_empty_foreign_query_is_a_valid_empty_set(self):
        results = [
            SimpleNamespace(stdout="bash 5.2-1\n"),
            SimpleNamespace(stdout="bash\n"),
            SimpleNamespace(stdout="", stderr="", returncode=1),
        ]
        with mock.patch.object(MODULE.subprocess, "run", side_effect=results) as run:
            inventory = MODULE.collect_inventory()
        self.assertEqual(inventory["package_count"], 1)
        self.assertEqual(inventory["foreign_package_count"], 0)
        self.assertFalse(inventory["packages"][0]["foreign_to_sync_databases"])
        self.assertEqual(run.call_args_list[2].args[0], ["pacman", "-Qm"])
        self.assertFalse(run.call_args_list[2].kwargs["check"])

    def test_foreign_query_failure_with_diagnostic_is_rejected(self):
        results = [
            SimpleNamespace(stdout="bash 5.2-1\n"),
            SimpleNamespace(stdout="bash\n"),
            SimpleNamespace(stdout="", stderr="pacman database error", returncode=1),
        ]
        with mock.patch.object(MODULE.subprocess, "run", side_effect=results):
            with self.assertRaises(subprocess.CalledProcessError):
                MODULE.collect_inventory()

    def test_explicit_package_query_accepts_names_only(self):
        self.assertEqual(MODULE.package_names("bash\nvim\n", "explicit"), {"bash", "vim"})

    def test_inconsistent_pacman_results_are_rejected(self):
        results = [
            SimpleNamespace(stdout="bash 5.2-1\n"),
            SimpleNamespace(stdout="missing-package\n"),
            SimpleNamespace(stdout="", stderr="", returncode=0),
        ]
        with mock.patch.object(MODULE.subprocess, "run", side_effect=results):
            with self.assertRaisesRegex(ValueError, "inconsistent"):
                MODULE.collect_inventory()

    def test_invalid_or_duplicate_package_rows_are_rejected(self):
        with self.assertRaises(ValueError):
            MODULE.package_rows("bash 5.2-1 extra\n", "installed")
        with self.assertRaises(ValueError):
            MODULE.package_rows("bash 5.2-1\nbash 5.2-2\n", "installed")
        with self.assertRaises(ValueError):
            MODULE.package_names("bash\nbash\n", "explicit")

    def test_pacman_failure_prevents_inventory_creation(self):
        with mock.patch.object(
            MODULE.subprocess, "run",
            side_effect=subprocess.CalledProcessError(1, ["pacman", "-Q"]),
        ):
            with self.assertRaises(subprocess.CalledProcessError):
                MODULE.collect_inventory()
        self.assertFalse((self.home / ".local/share/arch-hyprland-desktop").exists())

    def test_inventory_is_atomic_private_and_inside_home(self):
        inventory = {
            "format_version": 1,
            "captured_at": "2026-11-29T00:00:00+00:00",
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
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            target = MODULE.write_inventory(inventory)
        self.assertTrue(target.is_file())
        self.assertEqual(json.loads(target.read_text(encoding="utf-8")), inventory)
        self.assertEqual(target.stat().st_mode & 0o777, 0o600)
        self.assertEqual(target.parent.stat().st_mode & 0o777, 0o700)
        self.assertEqual(target.parent, self.home / ".local/share/arch-hyprland-desktop/inventories")

    def test_preexisting_inventory_directory_is_restricted_to_owner(self):
        directory = self.home / ".local/share/arch-hyprland-desktop/inventories"
        directory.mkdir(parents=True)
        directory.chmod(0o755)
        inventory = {
            "format_version": 1,
            "captured_at": "2026-11-29T00:00:00+00:00",
            "architecture": "x86_64",
            "source": "local-pacman-read-only-queries",
            "package_count": 0,
            "explicit_package_count": 0,
            "foreign_package_count": 0,
            "packages": [],
        }
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            target = MODULE.write_inventory(inventory)
        self.assertTrue(target.is_file())
        self.assertEqual(directory.stat().st_mode & 0o777, 0o700)
        self.assertEqual(target.stat().st_mode & 0o777, 0o600)

    def test_inventory_refuses_symlinked_destination(self):
        real = self.home / "real"
        real.mkdir()
        root = self.home / ".local/share/arch-hyprland-desktop"
        root.mkdir(parents=True)
        (root / "inventories").symlink_to(real, target_is_directory=True)
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            with self.assertRaises(MODULE.BACKUP.SafetyError):
                MODULE.write_inventory({"packages": []})


if __name__ == "__main__":
    unittest.main()
