from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "ci"))
import host_m1_complete_acceptance as acceptance  # noqa: E402


class CompleteInstallAcceptanceTests(unittest.TestCase):
    def run_with_host_mocks(
        self,
        native: tuple[int, int] = (12, 12),
        flatpak: tuple[int, int] = (4, 4),
        manifest: dict | None = None,
    ) -> dict[str, int]:
        patches = [
            patch.object(acceptance.baseline, "require_arch_user"),
            patch.object(acceptance.baseline, "read_repository_set", return_value={"core", "extra", "multilib"}),
            patch.object(acceptance.baseline, "read_installed_packages", return_value=set()),
            patch.object(acceptance.baseline, "read_foreign_packages", return_value=set()),
            patch.object(acceptance.baseline, "verify_base_manifest", return_value=36),
            patch.object(acceptance.baseline, "verify_native_applications", return_value=native),
            patch.object(acceptance.baseline, "verify_flatpak_sources", return_value=flatpak),
            patch.object(acceptance.baseline, "verify_plan_only"),
        ]
        if manifest is not None:
            patches.append(
                patch.object(acceptance.baseline.install_applications, "load_manifest", return_value=manifest)
            )
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7]:
            if len(patches) > 8:
                with patches[8]:
                    return acceptance.perform_acceptance()
            return acceptance.perform_acceptance()

    def test_accepts_exact_complete_16_application_set(self) -> None:
        result = self.run_with_host_mocks()
        self.assertEqual(
            result,
            {"base": 36, "applications": 16, "native": 12, "flatpak": 4},
        )

    def test_rejects_missing_native_application_package(self) -> None:
        with self.assertRaises(acceptance.baseline.AcceptanceError):
            self.run_with_host_mocks(native=(12, 11))

    def test_rejects_missing_flathub_application(self) -> None:
        with self.assertRaises(acceptance.baseline.AcceptanceError):
            self.run_with_host_mocks(flatpak=(4, 3))

    def test_rejects_manifest_cardinality_drift(self) -> None:
        manifest = copy.deepcopy(acceptance.baseline.install_applications.load_manifest())
        removed = manifest["workstation"]["packages"].pop()
        manifest["packages"].pop(removed)
        with self.assertRaises(acceptance.baseline.AcceptanceError):
            self.run_with_host_mocks(manifest=manifest)

    def test_rejects_source_distribution_drift(self) -> None:
        manifest = copy.deepcopy(acceptance.baseline.install_applications.load_manifest())
        first_native = next(
            name for name in manifest["workstation"]["packages"]
            if manifest["packages"][name]["source"] == "official"
        )
        manifest["packages"][first_native] = {
            "source": "flatpak",
            "app_id": "org.example.Replacement",
        }
        with self.assertRaises(acceptance.baseline.AcceptanceError):
            self.run_with_host_mocks(manifest=manifest)


if __name__ == "__main__":
    unittest.main()
