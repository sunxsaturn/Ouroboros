from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "install"))
import disable_testing_repositories as testing_repos


class DisableTestingRepositoriesTests(unittest.TestCase):
    def test_disables_all_testing_sections_and_preserves_official_sections(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "pacman.conf"
            config.write_text(
                "[options]\nArchitecture = auto\n"
                "[core]\nInclude = /etc/pacman.d/mirrorlist\n"
                "[core-testing]\nInclude = /etc/pacman.d/testing-mirrorlist\n"
                "[extra-testing]\nServer = https://example.invalid/$repo/os/$arch\n"
                "[extra]\nInclude = /etc/pacman.d/mirrorlist\n",
                encoding="utf-8",
            )
            self.assertTrue(testing_repos.disable_testing_sections(config))
            result = config.read_text(encoding="utf-8")
            self.assertIn("[core]", result)
            self.assertIn("[extra]", result)
            self.assertNotIn("\n[core-testing]", result)
            self.assertNotIn("\n[extra-testing]", result)
            self.assertIn("# disabled by Ouroboros: testing repository [core-testing]", result)
            self.assertTrue(config.with_name("pacman.conf.ouroboros-backup").exists())
            self.assertFalse(testing_repos.disable_testing_sections(config))

    def test_discovers_global_option_include_fragments(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fragment = root / "testing.conf"
            fragment.write_text(
                "[multilib-testing]\nServer = https://example.invalid/$repo/os/$arch\n",
                encoding="utf-8",
            )
            config = root / "pacman.conf"
            config.write_text(
                "[options]\nInclude = " + str(root / "*.conf") + "\n"
                "[core]\nInclude = /etc/pacman.d/mirrorlist\n",
                encoding="utf-8",
            )
            files = testing_repos.config_files(config, set())
            self.assertIn(fragment.resolve(), files)
            self.assertTrue(testing_repos.disable_testing_sections(fragment))
            self.assertNotIn("\n[multilib-testing]", fragment.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
