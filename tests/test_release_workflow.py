from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "publish-validated-release.yml"


class ValidatedReleaseWorkflowTests(unittest.TestCase):
    def test_release_requires_successful_physical_main_push(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("workflow_run:", source)
        self.assertIn("- Physical Arch Desktop CI", source)
        self.assertIn("github.event.workflow_run.conclusion == 'success'", source)
        self.assertIn("github.event.workflow_run.event == 'push'", source)
        self.assertIn("github.event.workflow_run.head_branch == 'main'", source)
        self.assertIn("github.event.workflow_run.repository.full_name == github.repository", source)

    def test_release_requires_portable_success_for_exact_same_commit(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('TARGET_SHA: ${{ github.event.workflow_run.head_sha }}', source)
        self.assertIn('select(.name == "Portable Arch CI"', source)
        self.assertIn('.head_sha == env.TARGET_SHA', source)
        self.assertIn('.status == "completed" and .conclusion == "success"', source)
        self.assertIn("ref: ${{ github.event.workflow_run.head_sha }}", source)

    def test_release_uses_version_file_and_does_not_move_existing_release(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("VERSION=\"$(tr -d", source)
        self.assertIn('NOTES="docs/releases/$VERSION.md"', source)
        self.assertIn('if gh release view "$TAG"', source)
        self.assertIn('gh release create "$TAG"', source)
        self.assertIn('--target "$TARGET_SHA"', source)
        self.assertIn('--notes-file "$NOTES"', source)
        self.assertIn("--latest", source)
        self.assertNotIn("git push --force", source)

    def test_release_action_is_pinned_and_permissions_are_minimal(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("actions: read", source)
        self.assertIn("contents: write", source)
        self.assertIn("actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1", source)
        self.assertNotIn("pull_request_target", source)


if __name__ == "__main__":
    unittest.main()
