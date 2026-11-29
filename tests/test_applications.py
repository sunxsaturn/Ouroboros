from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "install"))
import install_applications  # noqa: E402


class ApplicationManifestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = install_applications.load_manifest()

    def test_profiles_use_official_and_flatpak_sources_only(self):
        desktop = install_applications.resolve_profile(self.manifest, "desktop")
        self.assertEqual(
            {item["name"]: item["source"] for item in desktop},
            {"firefox": "official", "easyeffects": "official",
             "qpwgraph": "official", "guitarix": "official", "calf": "official"},
        )
        flatpak = install_applications.resolve_profile(self.manifest, "flatpak")
        self.assertTrue(flatpak)
        self.assertTrue(all(item["source"] == "flatpak" for item in flatpak))

    def test_flatpak_ids_are_explicit(self):
        packages = self.manifest["packages"]
        self.assertEqual(packages["discord"]["app_id"], "com.discordapp.Discord")
        self.assertEqual(packages["spotify"]["app_id"], "com.spotify.Client")
        self.assertEqual(packages["whatsie"]["app_id"], "com.ktechpit.whatsie")
        self.assertEqual(packages["reaper"]["app_id"], "fm.reaper.Reaper")
        self.assertEqual(packages["heroic-games-launcher"]["app_id"],
                         "com.heroicgameslauncher.hgl")

    def test_manifest_rejects_unsupported_sources_and_invalid_flatpak_ids(self):
        cases = [
            '[profiles.demo]\npackages=["sample"]\n[packages.sample]\nsource="third-party"\n',
            '[profiles.demo]\npackages=["sample"]\n[packages.sample]\nsource="flatpak"\napp_id="invalid"\n',
        ]
        for content in cases:
            with self.subTest(content=content), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "applications.toml"
                path.write_text(content, encoding="utf-8")
                with self.assertRaises(ValueError):
                    install_applications.load_manifest(path)

    def test_full_profile_deduplicates_packages(self):
        full = install_applications.resolve_profile(self.manifest, "full")
        names = [item["name"] for item in full]
        self.assertEqual(len(names), len(set(names)))

    def test_unknown_profile_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "unknown profile"):
            install_applications.resolve_profile(self.manifest, "does-not-exist")

    def test_profile_cycles_are_rejected(self):
        data = {"profiles": {"one": {"includes": ["two"]}, "two": {"includes": ["one"]}},
                "packages": {"sample": {"source": "official"}}}
        with self.assertRaisesRegex(ValueError, "cycle"):
            install_applications.resolve_profile(data, "one")

    def test_manifest_rejects_unknown_package_reference(self):
        content = '[profiles.demo]\npackages = ["missing"]\n[packages.present]\nsource = "official"\n'
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "applications.toml"
            path.write_text(content, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unknown package"):
                install_applications.load_manifest(path)

    def test_official_package_unavailability_blocks_preflight(self):
        selected = [{"name": "missing", "source": "official"}]
        with patch.object(install_applications.shutil, "which", return_value="/usr/bin/mock"), \
             patch.object(install_applications, "run_check", return_value=False):
            pending, blockers = install_applications.preflight(selected)
        self.assertFalse(pending)
        self.assertTrue(any("not available" in item for item in blockers))

    def test_flatpak_preflight_requires_flatpak(self):
        selected = [{"name": "discord", "source": "flatpak", "app_id": "com.discordapp.Discord"}]
        with patch.object(install_applications.shutil, "which", return_value=None):
            pending, blockers = install_applications.preflight(selected)
        self.assertFalse(pending)
        self.assertTrue(any("flatpak is required" in item for item in blockers))

    def test_flatpak_preflight_allows_first_run_remote_setup(self):
        selected = [{"name": "discord", "source": "flatpak", "app_id": "com.discordapp.Discord"}]
        with patch.object(install_applications.shutil, "which", return_value="/usr/bin/flatpak"), \
             patch.object(install_applications, "run_check", return_value=False), \
             patch.object(install_applications, "flatpak_remote_configured", return_value=False):
            pending, blockers = install_applications.preflight(selected)
        self.assertEqual(pending, selected)
        self.assertFalse(blockers)

    def test_clean_install_can_preflight_flatpak_from_base_manifest(self):
        selected = [{"name": "discord", "source": "flatpak", "app_id": "com.discordapp.Discord"}]
        with patch.object(install_applications.shutil, "which", return_value="/usr/bin/mock"), \\
             patch.object(install_applications, "run_check", side_effect=[True, False]), \\
             patch.object(install_applications, "flatpak_remote_configured", return_value=False):
            pending, blockers = install_applications.preflight(
                selected, flatpak_will_be_installed=True
            )
        self.assertEqual(pending, selected)
        self.assertFalse(blockers)

    def test_dependency_resolution_failure_blocks_before_apply(self):
        selected = [{"name": "sample", "source": "official"}]
        with patch.object(install_applications.shutil, "which", return_value="/usr/bin/mock"), \
             patch.object(install_applications, "run_check", side_effect=[False, True, False]):
            pending, blockers = install_applications.preflight(selected)
        self.assertTrue(pending)
        self.assertTrue(any("dependency resolution failed" in item for item in blockers))


if __name__ == "__main__":
    unittest.main()
