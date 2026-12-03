import importlib.util
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(ROOT / "scripts"))

from settings import sddm  # noqa: E402


class SDDMSettingsTests(unittest.TestCase):
    def test_installed_theme_discovery_reads_declared_background_key(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            theme = root / "sample-theme"
            theme.mkdir()
            (theme / "metadata.desktop").write_text(
                "[SddmGreeterTheme]\nName=Sample Theme\nConfigFile=theme.conf\n",
                encoding="utf-8",
            )
            (theme / "theme.conf").write_text(
                "[General]\nbackground=default.png\n",
                encoding="utf-8",
            )
            with patch.object(sddm, "THEME_ROOT", root):
                found = sddm.list_themes()
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].name, "sample-theme")
        self.assertEqual(found[0].display_name, "Sample Theme")
        self.assertTrue(found[0].supports_background)
        self.assertEqual(found[0].background_section, "General")
        self.assertEqual(found[0].background_key, "background")

    def test_theme_discovery_excludes_installer_backup_directories(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            theme = root / "ouroboros-glass"
            backup = root / "ouroboros-glass.backup.20261203T034748Z"
            for directory in (theme, backup):
                directory.mkdir()
                (directory / "metadata.desktop").write_text(
                    "\n".join((
                        "[SddmGreeterTheme]",
                        "Name=Ouroboros Glass",
                        "ConfigFile=theme.conf",
                        "",
                    )),
                    encoding="utf-8",
                )
                (directory / "theme.conf").write_text(
                    "\n".join(("[General]", "background=default.png", "")),
                    encoding="utf-8",
                )
            with patch.object(sddm, "THEME_ROOT", root):
                found = sddm.list_themes()
        self.assertEqual([item.name for item in found], ["ouroboros-glass"])
        self.assertEqual([item.display_name for item in found], ["Ouroboros Glass"])

    def test_theme_without_background_key_is_still_selectable(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            theme = root / "plain"
            theme.mkdir()
            (theme / "metadata.desktop").write_text(
                "[SddmGreeterTheme]\nName=Plain\n",
                encoding="utf-8",
            )
            (theme / "theme.conf").write_text("[General]\nshowClock=true\n", encoding="utf-8")
            with patch.object(sddm, "THEME_ROOT", root):
                found = sddm.list_themes()
        self.assertEqual(len(found), 1)
        self.assertFalse(found[0].supports_background)

    def test_theme_discovery_skips_symlinked_theme_directories(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "themes"
            root.mkdir()
            outside = Path(temporary) / "outside"
            outside.mkdir()
            (outside / "metadata.desktop").write_text(
                "[SddmGreeterTheme]\nName=Outside\n", encoding="utf-8"
            )
            (root / "linked").symlink_to(outside, target_is_directory=True)
            with patch.object(sddm, "THEME_ROOT", root):
                found = sddm.list_themes()
        self.assertEqual(found, [])

    def test_request_schema_and_ranges_are_bounded(self):
        valid = {
            "theme": "breeze",
            "font": "",
            "cursor_theme": "",
            "cursor_size": 24,
            "background": "",
        }
        self.assertEqual(sddm._validate_user_request(valid), valid)
        mounted_wallpaper = {
            **valid,
            "background": "/mnt/SSD SATA/Wallpapers Sun/current.png",
        }
        self.assertEqual(sddm._validate_user_request(mounted_wallpaper), mounted_wallpaper)
        storage_wallpaper = {**valid, "background": "/mnt/storage/wall.png"}
        self.assertEqual(sddm._validate_user_request(storage_wallpaper), storage_wallpaper)
        for changes in (
            {"theme": "../etc"},
            {"cursor_size": 15},
            {"cursor_size": True},
            {"font": "Noto Sans\n[General]\nHaltCommand=bad"},
            {"cursor_theme": "../default"},
            {"background": "/home/user/wall.svg"},
        ):
            with self.subTest(changes=changes):
                request = {**valid, **changes}
                with self.assertRaises(sddm.SDDMSettingsError):
                    sddm._validate_user_request(request)

    def test_apply_refuses_background_for_theme_without_declared_key(self):
        theme = sddm.Theme("plain", "Plain", Path("/themes/plain"), "theme.conf", None, None)
        payload = {
            "theme": "plain",
            "font": "",
            "cursor_theme": "",
            "cursor_size": 24,
            "background": "/home/user/wall.png",
        }
        with patch.object(sddm, "list_themes", return_value=[theme]), \
             patch.object(sddm, "available_fonts", return_value=[]), \
             patch.object(sddm, "available_cursor_themes", return_value=[]), \
             patch.object(sddm, "_run_privileged") as run:
            with self.assertRaisesRegex(sddm.SDDMSettingsError, "does not declare"):
                sddm.apply_settings(payload)
        run.assert_not_called()

    def test_preview_invokes_only_sddm_test_mode(self):
        theme = sddm.Theme("breeze", "Breeze", Path("/themes/breeze"), "theme.conf", None, None)
        with patch.object(sddm, "list_themes", return_value=[theme]), \
             patch.object(sddm.shutil, "which", side_effect=lambda name, path=None: (
                 "/usr/bin/sddm-greeter-qt6" if name == "sddm-greeter-qt6" else None
             )) as which, \
             patch.object(sddm.subprocess, "Popen", return_value=SimpleNamespace(pid=1234)) as popen:
            self.assertEqual(sddm.preview_theme("breeze"), 1234)
        self.assertEqual(which.call_args_list[0].args[0], "sddm-greeter-qt6")
        command = popen.call_args.args[0]
        self.assertEqual(command[:3], ["/usr/bin/sddm-greeter-qt6", "--test-mode", "--theme"])
        self.assertNotIn("systemctl", command)

    def test_privileged_client_refuses_missing_root_owned_helper(self):
        with tempfile.TemporaryDirectory() as temporary:
            with patch.object(sddm, "HELPER", Path(temporary) / "missing-helper"):
                with self.assertRaisesRegex(sddm.SDDMSettingsError, "helper is not installed"):
                    sddm._run_privileged("apply", {
                        "theme": "breeze", "font": "", "cursor_theme": "",
                        "cursor_size": 24, "background": "",
                    })

    def test_controller_source_compiles(self):
        source = (ROOT / "scripts" / "settings" / "sddm.py").read_text(encoding="utf-8")
        compile(source, "scripts/settings/sddm.py", "exec")


if __name__ == "__main__":
    unittest.main()
