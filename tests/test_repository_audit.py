"""Regression tests for the repository-wide audit and runner separation."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "ci"))
import repository_audit  # noqa: E402


class RepositoryAuditTests(unittest.TestCase):
    def test_jsonc_comments_and_trailing_commas_preserve_quoted_urls(self):
        source = '''{
          "url": "https://example.test/a//b",
          "literal": "/* not a comment */",
          // a real line comment
          "items": [1, 2,],
        }'''
        parsed = repository_audit.parse_jsonc(source)
        self.assertEqual(parsed["url"], "https://example.test/a//b")
        self.assertEqual(parsed["literal"], "/* not a comment */")
        self.assertEqual(parsed["items"], [1, 2])

    def test_delimiter_audit_ignores_comments_and_quoted_braces(self):
        repository_audit.check_balanced_delimiters(
            'Item { property string text: "}" /* } */; // ]\n child: Item {} }',
            "qml",
        )
        with self.assertRaises(ValueError):
            repository_audit.check_balanced_delimiters("Item { child: Item {}", "qml")

    def test_high_confidence_secret_patterns_are_detected(self):
        token = "ghp_" + ("A" * 36)
        self.assertIn("github-token", repository_audit.find_secret_patterns(token))
        self.assertEqual(repository_audit.find_secret_patterns("ghp_placeholder"), [])

    def test_only_documented_synthetic_redaction_fixtures_are_masked(self):
        path = "tests/test_diagnostics_redaction.py"
        source = (ROOT / path).read_text(encoding="utf-8")
        masked = repository_audit.mask_known_test_fixtures(path, source)
        self.assertEqual(repository_audit.find_secret_patterns(masked), [])
        with self.assertRaises(ValueError):
            repository_audit.mask_known_test_fixtures(path, "changed fixture")

    def test_every_deployment_payload_is_required_by_installer_preflight(self):
        payloads = set()
        for path in (
            ROOT / "scripts/install/deploy-settings.py",
            ROOT / "scripts/install/deploy-control-center.py",
        ):
            payloads.update(repository_audit.source_files_from_deployer(path))
        installer = (ROOT / "install.sh").read_text(encoding="utf-8")
        required = repository_audit.installer_required_paths(installer)
        self.assertLessEqual(payloads, required)
        self.assertIn('cmp -s -- "$ROOT/config/hyprland/hyprland.lua" "$CONFIG_HOME/hypr/hyprland.lua"', installer)

    def test_graphical_and_headless_runners_have_separate_labels(self):
        workflow = (ROOT / ".github/workflows/physical-ci.yml").read_text(encoding="utf-8")
        graphical = (ROOT / "scripts/runner/setup-arch-runner.sh").read_text(encoding="utf-8")
        headless = (ROOT / "scripts/ci/reconfigure-physical-runner.sh").read_text(encoding="utf-8")
        resume = (ROOT / "scripts/ci/complete-physical-runner-service.sh").read_text(encoding="utf-8")
        runs_on = workflow.split("runs-on:", 1)[1].split("timeout-minutes:", 1)[0]
        self.assertIn("wayland", runs_on)
        self.assertIn("wayland", graphical)
        self.assertIn("--labels arch-headless", headless)
        self.assertIn("arch-headless", resume)
        self.assertIn('EXPECTED_LABEL="arch-headless"', resume)
        self.assertIn('EXPECTED_LABEL="arch-desktop"', resume)
        self.assertNotIn("--labels arch-desktop", headless)


if __name__ == "__main__":
    unittest.main()
