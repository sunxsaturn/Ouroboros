from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "install"))
import install_applications  # noqa: E402


class ApplicationManifestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = install_applications.load_manifest()

    def test_profiles_resolve_expected_official_and_external_sources(self):
        desktop = install_applications.resolve_profile(self.manifest, "desktop")
        self.assertTrue(desktop)
        self.assertTrue(all(item["source"] == "official" for item in desktop))
        external = install_applications.resolve_profile(self.manifest, "external")
        self.assertTrue(external)
        self.assertTrue(all(item["source"] == "aur" for item in external))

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
        import tempfile
        content = '[profiles.demo]\npackages = ["missing"]\n[packages.present]\nsource = "official"\n'
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "applications.toml"
            path.write_text(content, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unknown package"):
                install_applications.load_manifest(path)

    def test_official_package_unavailability_blocks_preflight(self):
        from unittest.mock import patch
        selected = [{"name": "missing", "source": "official"}]
        with patch.object(install_applications.shutil, "which", return_value="/usr/bin/mock"), \
             patch.object(install_applications, "run_check", return_value=False):
            pending, blockers = install_applications.preflight(selected, allow_aur=False)
        self.assertFalse(pending)
        self.assertTrue(any("not available" in item for item in blockers))

    def test_aur_requires_explicit_opt_in_and_existing_helper(self):
        from unittest.mock import patch
        selected = [{"name": "external-app", "source": "aur"}]
        with patch.object(install_applications.shutil, "which", return_value=None), \
             patch.object(install_applications, "run_check", return_value=False):
            _, blocked = install_applications.preflight(selected, allow_aur=False)
            _, no_helper = install_applications.preflight(selected, allow_aur=True)
        self.assertTrue(any("--allow-aur" in item for item in blocked))
        self.assertTrue(any("paru" in item for item in no_helper))

    def test_aur_installation_is_never_elevated(self):
        script = (ROOT / "scripts" / "install" / "install_applications.py").read_text(encoding="utf-8")
        self.assertIn('["paru", "-S", "--needed", *aur]', script)
        self.assertNotIn('["sudo", "paru"', script)

    def test_dependency_resolution_failure_blocks_before_apply(self):
        from unittest.mock import patch
        selected = [{"name": "sample", "source": "official"}]
        with patch.object(install_applications.shutil, "which", return_value="/usr/bin/mock"), \
             patch.object(install_applications, "run_check", side_effect=[False, True, False]):
            pending, blockers = install_applications.preflight(selected, allow_aur=False)
        self.assertTrue(pending)
        self.assertTrue(any("dependency resolution failed" in item for item in blockers))


if __name__ == "__main__":
    unittest.main()

    def test_official_package_unavailability_blocks_preflight(self):
        from unittest.mock import patch
        selected = [{"name": "missing", "source": "official"}]
        with patch.object(install_applications.shutil, "which", return_value="/usr/bin/mock"), \
             patch.object(install_applications, "run_check", return_value=False):
            pending, blockers = install_applications.preflight(selected, allow_aur=False)
        self.assertTrue(pending)
        self.assertTrue(any("not available" in item for item in blockers))

    def test_aur_requires_explicit_opt_in_and_existing_helper(self):
        from unittest.mock import patch
        selected = [{"name": "external-app", "source": "aur"}]
        with patch.object(install_applications.shutil, "which", return_value=None), \
             patch.object(install_applications, "run_check", return_value=False):
            _, blocked = install_applications.preflight(selected, allow_aur=False)
            _, no_helper = install_applications.preflight(selected, allow_aur=True)
        self.assertTrue(any("--allow-aur" in item for item in blocked))
        self.assertTrue(any("paru" in item for item in no_helper))

    def test_aur_installation_is_never_elevated(self):
        script = (ROOT / "scripts" / "install" / "install_applications.py").read_text(encoding="utf-8")
        self.assertIn('["paru", "-S", "--needed", *aur]', script)
        self.assertNotIn('["sudo", "paru"', script)

