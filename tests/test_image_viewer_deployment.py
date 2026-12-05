from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "install"))
import deploy_image_viewer  # noqa: E402


class ImageViewerDeploymentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name)
        self.config_home = self.home / ".config"
        self.data_home = self.home / ".local" / "share"
        self.environment = patch.dict(
            os.environ,
            {
                "HOME": str(self.home),
                "XDG_CONFIG_HOME": str(self.config_home),
                "XDG_DATA_HOME": str(self.data_home),
            },
        )
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def run_cli(self, *arguments: str, available: bool = True) -> int:
        def which(name: str):
            return f"/usr/bin/{name}" if available or name not in {"imv", "imv-dir"} else None

        with patch.object(deploy_image_viewer.os, "geteuid", return_value=1000), \
             patch.object(deploy_image_viewer.shutil, "which", side_effect=which), \
             patch.object(sys, "argv", ["deploy-image-viewer.py", *arguments]), \
             patch("builtins.print"):
            return deploy_image_viewer.main()

    def test_dry_run_is_plan_only(self) -> None:
        self.assertEqual(self.run_cli("--dry-run"), 0)
        self.assertFalse(self.config_home.exists())
        self.assertFalse(self.data_home.exists())

    def test_apply_installs_folder_aware_launcher_and_missing_defaults(self) -> None:
        self.assertEqual(self.run_cli("--apply"), 0)
        desktop = self.data_home / "applications" / deploy_image_viewer.DESKTOP_ID
        self.assertTrue(desktop.is_file())
        content = desktop.read_text(encoding="utf-8")
        self.assertIn("Exec=imv-dir %f\n", content)
        self.assertIn("TryExec=imv-dir\n", content)

        imv_config = (self.config_home / "imv" / "config").read_text(encoding="utf-8")
        options = deploy_image_viewer.parse_imv_options(imv_config)
        self.assertEqual(options["overlay"], "true")
        self.assertEqual(options["overlay_text"], '"${imv_width} × ${imv_height} px"')

        mimeapps = (self.config_home / "mimeapps.list").read_text(encoding="utf-8")
        defaults = deploy_image_viewer.parse_default_applications(mimeapps)
        self.assertEqual(set(deploy_image_viewer.IMAGE_MIME_TYPES), set(defaults))
        self.assertTrue(all(
            defaults[mime] == f"{deploy_image_viewer.DESKTOP_ID};"
            for mime in deploy_image_viewer.IMAGE_MIME_TYPES
        ))

    def test_existing_user_defaults_and_other_sections_are_preserved(self) -> None:
        self.config_home.mkdir(parents=True)
        existing = (
            "[Default Applications]\n"
            "image/png=org.example.CustomViewer.desktop;\n"
            "text/plain=org.example.TextEditor.desktop;\n"
            "\n[Added Associations]\n"
            "image/png=org.example.CustomViewer.desktop;\n"
        )
        (self.config_home / "mimeapps.list").write_text(existing, encoding="utf-8")
        self.assertEqual(self.run_cli("--apply"), 0)

        updated = (self.config_home / "mimeapps.list").read_text(encoding="utf-8")
        defaults = deploy_image_viewer.parse_default_applications(updated)
        self.assertEqual(defaults["image/png"], "org.example.CustomViewer.desktop;")
        self.assertEqual(defaults["text/plain"], "org.example.TextEditor.desktop;")
        self.assertIn("[Added Associations]\nimage/png=org.example.CustomViewer.desktop;", updated)
        self.assertEqual(defaults["image/jpeg"], f"{deploy_image_viewer.DESKTOP_ID};")

    def test_existing_imv_options_are_preserved_and_missing_resolution_overlay_is_added(self) -> None:
        imv_config_dir = self.config_home / "imv"
        imv_config_dir.mkdir(parents=True)
        original = (
            "[options]\\n"
            "overlay = false\\n"
            "background = 101010\\n"
            "\\n[binds]\\n"
            "q = quit\\n"
        )
        (imv_config_dir / "config").write_text(original, encoding="utf-8")
        self.assertEqual(self.run_cli("--apply"), 0)

        updated = (imv_config_dir / "config").read_text(encoding="utf-8")
        options = deploy_image_viewer.parse_imv_options(updated)
        self.assertEqual(options["overlay"], "false")
        self.assertEqual(options["background"], "101010")
        self.assertEqual(options["overlay_text"], '"${imv_width} × ${imv_height} px"')
        self.assertIn("[binds]\\nq = quit\\n", updated)

    def test_apply_refuses_to_replace_a_symlinked_desktop_entry(self) -> None:
        app_dir = self.data_home / "applications"
        app_dir.mkdir(parents=True)
        target = self.home / "user-owned.desktop"
        target.write_text("user file\n", encoding="utf-8")
        (app_dir / deploy_image_viewer.DESKTOP_ID).symlink_to(target)
        self.assertEqual(self.run_cli("--apply"), 1)
        self.assertEqual(target.read_text(encoding="utf-8"), "user file\n")

    def test_apply_requires_both_imv_executables(self) -> None:
        self.assertEqual(self.run_cli("--apply", available=False), 1)
        self.assertFalse(self.data_home.exists())

    def test_verify_passes_after_deployment(self) -> None:
        self.assertEqual(self.run_cli("--apply"), 0)
        self.assertEqual(self.run_cli("--verify"), 0)


if __name__ == "__main__":
    unittest.main()
