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

    def test_every_application_uses_flatpak(self):
        self.assertTrue(all(p["source"] == "flatpak"
                            for p in self.manifest["packages"].values()))
        self.assertEqual(
            {p["name"] for p in install_applications.resolve_profile(self.manifest, "desktop")},
            {"firefox", "easyeffects", "qpwgraph", "guitarix", "calf-plugins"},
        )

    def test_stable_firefox_is_the_only_browser(self):
        packages = self.manifest["packages"]
        self.assertEqual(packages["firefox"]["app_id"], "org.mozilla.firefox")
        self.assertNotIn("firefox-nightly", packages)

    def test_all_declared_application_ids_are_valid(self):
        for name, package in self.manifest["packages"].items():
            with self.subTest(name=name):
                self.assertRegex(package["app_id"], install_applications.APP_ID_RE)

    def test_calf_extension_branch_is_explicit(self):
        self.assertEqual(self.manifest["packages"]["calf-plugins"]["branch"], "25.08")

    def test_manifest_rejects_native_application_sources(self):
        content = '[profiles.demo]\npackages=["sample"]\n[packages.sample]\nsource="official"\napp_id="org.example.App"\n'
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "applications.toml"
            path.write_text(content, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "must use the flatpak source"):
                install_applications.load_manifest(path)

    def test_manifest_rejects_invalid_app_ids_and_branches(self):
        cases = [
            '[profiles.demo]\npackages=["sample"]\n[packages.sample]\nsource="flatpak"\napp_id="invalid"\n',
            '[profiles.demo]\npackages=["sample"]\n[packages.sample]\nsource="flatpak"\napp_id="org.example.App"\nbranch="../unsafe"\n',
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
        self.assertTrue(all(item["source"] == "flatpak" for item in full))

    def test_unknown_profile_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "unknown profile"):
            install_applications.resolve_profile(self.manifest, "does-not-exist")

    def test_profile_cycles_are_rejected(self):
        data = {"profiles": {"one": {"includes": ["two"]}, "two": {"includes": ["one"]}},
                "packages": {"sample": {"source": "flatpak", "app_id": "org.example.App"}}}
        with self.assertRaisesRegex(ValueError, "cycle"):
            install_applications.resolve_profile(data, "one")

    def test_manifest_rejects_unknown_application_reference(self):
        content = '[profiles.demo]\npackages = ["missing"]\n[packages.present]\nsource = "flatpak"\napp_id = "org.example.App"\n'
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "applications.toml"
            path.write_text(content, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unknown application"):
                install_applications.load_manifest(path)

    def test_flatpak_preflight_requires_flatpak_or_base_bootstrap(self):
        selected = [{"name": "firefox", "source": "flatpak", "app_id": "org.mozilla.firefox"}]
        with patch.object(install_applications.shutil, "which", return_value=None):
            pending, blockers = install_applications.preflight(selected)
        self.assertFalse(pending)
        self.assertTrue(blockers)
        with patch.object(install_applications.shutil, "which", side_effect=[None, "/usr/bin/pacman"]), \
             patch.object(install_applications, "run_check", side_effect=[True, False]), \
             patch.object(install_applications, "flatpak_remote_configured", return_value=False):
            pending, blockers = install_applications.preflight(
                selected, flatpak_will_be_installed=True
            )
        self.assertEqual(pending, selected)
        self.assertFalse(blockers)

    def test_flatpak_preflight_accepts_first_remote_setup(self):
        selected = [{"name": "firefox", "source": "flatpak", "app_id": "org.mozilla.firefox"}]
        with patch.object(install_applications.shutil, "which", return_value="/usr/bin/flatpak"), \
             patch.object(install_applications, "run_check", return_value=False), \
             patch.object(install_applications, "flatpak_remote_configured", return_value=False):
            pending, blockers = install_applications.preflight(selected)
        self.assertEqual(pending, selected)
        self.assertFalse(blockers)

    def test_flathub_lookup_failure_blocks(self):
        selected = [{"name": "firefox", "source": "flatpak", "app_id": "org.mozilla.firefox"}]
        with patch.object(install_applications.shutil, "which", return_value="/usr/bin/flatpak"), \
             patch.object(install_applications, "flatpak_remote_configured", return_value=True), \
             patch.object(install_applications, "run_check", return_value=False):
            pending, blockers = install_applications.preflight(selected)
        self.assertEqual(pending, selected)
        self.assertTrue(any("unavailable" in b for b in blockers))


if __name__ == "__main__":
    unittest.main()
