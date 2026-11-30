from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "install" / "disable-testing-repositories.py"
SPEC = importlib.util.spec_from_file_location("disable_testing_repositories", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class PacmanRepositoryPolicyTests(unittest.TestCase):
    def test_disables_all_testing_sections_including_include_directives(self):
        source = (
            "[core]\nInclude = /etc/pacman.d/mirrorlist\n"
            "[core-testing]\nInclude = /etc/pacman.d/mirrorlist\n"
            "[extra]\nInclude = /etc/pacman.d/mirrorlist\n"
            "[extra-testing]\nInclude = /etc/pacman.d/mirrorlist\n"
            "[multilib]\nInclude = /etc/pacman.d/mirrorlist\n"
            "[multilib-testing]\nInclude = /etc/pacman.d/mirrorlist\n"
        )
        result = MODULE.sanitized_config(source)
        self.assertIn("[core]\nInclude = /etc/pacman.d/mirrorlist\n", result)
        self.assertIn("[extra]\nInclude = /etc/pacman.d/mirrorlist\n", result)
        self.assertIn("[multilib]\nInclude = /etc/pacman.d/mirrorlist\n", result)
        self.assertNotIn("\n[core-testing]", result)
        self.assertNotIn("\n[extra-testing]", result)
        self.assertNotIn("\n[multilib-testing]", result)
        self.assertIn("# Include = /etc/pacman.d/mirrorlist", result)

    def test_preserves_unrelated_repository_blocks(self):
        source = "[core]\nServer = stable\n[custom]\nServer = custom\n[extra-testing]\nInclude = mirrors\n"
        result = MODULE.sanitized_config(source)
        self.assertTrue(result.startswith("[core]\nServer = stable\n[custom]\nServer = custom\n"))

    def test_duplicate_testing_sections_are_all_disabled(self):
        source = "[core-testing]\nInclude = one\n[core]\nServer = stable\n[core-testing]\nInclude = two\n"
        result = MODULE.sanitized_config(source)
        self.assertEqual(result.count("# [core-testing]"), 2)
        self.assertIn("# Include = one", result)
        self.assertIn("# Include = two", result)

    def test_transformation_is_idempotent(self):
        once = MODULE.sanitized_config("[extra-testing]\nInclude = mirrors\n[extra]\nServer = stable\n")
        self.assertEqual(MODULE.sanitized_config(once), once)

    def test_blank_lines_and_existing_comments_are_preserved(self):
        source = "[extra-testing]\n# retained comment\n\nInclude = mirrors\n[extra]\nServer = stable\n"
        result = MODULE.sanitized_config(source)
        self.assertIn("# retained comment\n\n# Include = mirrors", result)
        self.assertTrue(result.endswith("[extra]\nServer = stable\n"))

    def test_refuses_symlink_configuration(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "real.conf"
            target.write_text("[core-testing]\nInclude = mirrors\n", encoding="utf-8")
            link = root / "pacman.conf"
            link.symlink_to(target)
            with self.assertRaises(ValueError):
                MODULE.disable_testing_repositories(link)
            self.assertEqual(target.read_text(encoding="utf-8"), "[core-testing]\nInclude = mirrors\n")


if __name__ == "__main__":
    unittest.main()
