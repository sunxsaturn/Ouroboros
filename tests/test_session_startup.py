from pathlib import Path
import importlib.util
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
STARTUP = ROOT / "scripts" / "session" / "startup.py"
SPEC = importlib.util.spec_from_file_location("ouroboros_session_startup", STARTUP)
assert SPEC and SPEC.loader
startup = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(startup)


class SessionStartupTests(unittest.TestCase):
    def test_waybar_is_started_after_wallpaper_and_appearance_with_explicit_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            config = home / ".config" / "waybar"
            config.mkdir(parents=True)
            (config / "config.jsonc").write_text("{}", encoding="utf-8")
            (config / "style.css").write_text("/* glass */", encoding="utf-8")
            events = []

            def fake_optional(command, runner, timeout=12):
                events.append(("run", list(command)))
                return True

            def fake_launch(command, *, which, launcher):
                events.append(("launch", list(command)))
                return True

            with (
                patch.object(startup, "_prepare_wallpaper", side_effect=lambda *a, **k: events.append(("wallpaper", None)) or "ready"),
                patch.object(startup.appearance, "ensure_default_mode", return_value={"mode": "dark", "changed": False}) as ensure,
                patch.object(startup.appearance, "set_mode", side_effect=lambda mode, root: events.append(("appearance", mode))) as apply,
                patch.object(startup, "_run_optional", side_effect=fake_optional),
                patch.object(startup, "_launch", side_effect=fake_launch),
            ):
                result = startup.run_startup(
                    home=home,
                    project_root=ROOT,
                    wallpaper_directories=[],
                    wallpaper_wait_seconds=0,
                )

            labels = [event[0] for event in events]
            self.assertLess(labels.index("wallpaper"), labels.index("appearance"))
            self.assertLess(labels.index("appearance"), labels.index("launch"))
            waybar = next(event[1] for event in events if event[0] == "launch")
            self.assertEqual(waybar[:2], ["waybar", "--config"])
            self.assertEqual(waybar[2], str(config / "config.jsonc"))
            self.assertEqual(waybar[3], "--style")
            self.assertEqual(waybar[4], str(config / "style.css"))
            ensure.assert_called_once()
            apply.assert_called_once_with("dark", root=ROOT)
            self.assertEqual(result["status"], "started")

    def test_wallpaper_mount_wait_finds_existing_local_images(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / "Wallpapers Sun"
            folder.mkdir()
            (folder / "wallpaper.png").write_bytes(b"image")
            found = startup._wait_for_image_folder(
                [folder],
                wait_seconds=0,
                sleep=lambda _seconds: self.fail("No wait should be needed for a mounted folder."),
                monotonic=lambda: 0.0,
            )
            self.assertEqual(found, folder.resolve())

    def test_first_run_selects_a_ready_library_without_overriding_saved_preferences(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            folder = home / "Wallpapers Sun"
            folder.mkdir()
            (folder / "one.jpg").write_bytes(b"image")
            with patch.object(startup.engine, "_read", return_value=None), patch.object(
                startup.engine, "initialize_default_library", return_value=True
            ) as initialize:
                result = startup._prepare_wallpaper(
                    home,
                    directories=[folder],
                    wait_seconds=0,
                    sleep=lambda _seconds: None,
                    monotonic=lambda: 0.0,
                )
            self.assertIn("15-minute", result)
            initialize.assert_called_once_with(home=home, directories=[folder.resolve()])


if __name__ == "__main__":
    unittest.main()
