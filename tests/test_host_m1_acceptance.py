from __future__ import annotations

import subprocess
import unittest
from unittest.mock import patch

from scripts.ci import host_m1_acceptance as host


class M1HostAcceptanceTests(unittest.TestCase):
    def test_repository_list_requires_official_sets_and_no_testing_repositories(self):
        self.assertEqual(host.OFFICIAL_REPOSITORIES, {"core", "extra", "multilib"})
        self.assertTrue(host.REQUIRED_REPOSITORIES <= host.OFFICIAL_REPOSITORIES)
        completed = subprocess.CompletedProcess(
            args=["pacman-conf", "--repo-list"], returncode=0,
            stdout="core\\nextra\\nmultilib\\n", stderr=""
        )
        with patch.object(host, "run_read_only", return_value=completed):
            self.assertEqual(host.read_repository_set(), {"core", "extra", "multilib"})

    def test_repository_acceptance_rejects_testing_repositories(self):
        completed = subprocess.CompletedProcess(
            args=["pacman-conf", "--repo-list"], returncode=0,
            stdout="core\\nextra\\nmultilib\\ncore-testing\\n", stderr=""
        )
        with patch.object(host, "run_read_only", return_value=completed):
            with self.assertRaisesRegex(host.AcceptanceError, "testing repositories must be disabled"):
                host.read_repository_set()

    def test_package_inventory_parser_accepts_unique_rows(self):
        self.assertEqual(host.parse_package_names("bash 5.2\nlinux 6.1\n"), {"bash", "linux"})

    def test_package_inventory_parser_rejects_duplicates(self):
        with self.assertRaisesRegex(host.AcceptanceError, "duplicate"):
            host.parse_package_names("bash 5.2\nbash 5.3\n")

    def test_package_inventory_parser_rejects_malformed_rows(self):
        with self.assertRaisesRegex(host.AcceptanceError, "invalid package"):
            host.parse_package_names("not-a-package-row\n")

    def test_base_manifest_requires_every_package_installed(self):
        with self.assertRaisesRegex(host.AcceptanceError, "required base packages"):
            host.verify_base_manifest({"bash"}, set())

    def test_base_manifest_rejects_foreign_target(self):
        manifest = host.ROOT / "manifests" / "base.txt"
        packages = [line.strip() for line in manifest.read_text().splitlines()
                    if line.strip() and not line.lstrip().startswith("#")]
        with self.assertRaisesRegex(host.AcceptanceError, "classified as foreign"):
            host.verify_base_manifest(set(packages), {packages[0]})

    def test_base_manifest_passes_with_complete_native_inventory(self):
        manifest = host.ROOT / "manifests" / "base.txt"
        packages = [line.split("#", 1)[0].strip() for line in manifest.read_text().splitlines()]
        packages = {item for item in packages if item}
        self.assertEqual(host.verify_base_manifest(packages, set()), len(packages))


if __name__ == "__main__":
    unittest.main()
