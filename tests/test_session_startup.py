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
    def _home(self, temporary):
        home = Path(temporary) / "home"
        config = home / ".config" / "waybar"
        config.mkdir(parents=True)
        (config / "config.jsonc").write_text("{}", encoding="utf-8")
        (config / "style.css").write_text("/* glass */", encoding="utf-8")
        return home, config

    def _appearance_patches(self, events):
        return (
            patch.object(
                startup.appearance, "ensure_default_mode",
                return_value={"mode": "dark", "changed": False},
            ),
            patch.object(
                startup.appearance, "set_mode",
                side_effect=lambda mode, root: events.append(("appearance", mode)),
            ),
        )

    def test_waybar_service_starts_after_wallpaper_and_appearance(self):
        with tempfile.TemporaryDirectory() as temporary:
            home, _config = self._home(temporary)
            events = []

            def fake_optional(command, runner, timeout=12):
                events.append(("run", list(command)))
                return True

            def fake_launch(command, *, which, launcher):
                events.append(("launch", list(command)))
                return True

            ensure_patch, appearance_patch = self._appearance_patches(events)
            with (
                patch.object(startup, "_prepare_wallpaper",
                             side_effect=lambda *a, **k: events.append(("wallpaper", None)) or "ready"),
                ensure_patch as ensure,
                appearance_patch as apply,
                patch.object(startup, "_run_optional", side_effect=fake_optional),
                patch.object(startup, "_launch", side_effect=fake_launch),
                patch.object(startup, "_log"),
            ):
                result = startup.run_startup(
                    home=home, project_root=ROOT,
                    wallpaper_directories=[], wallpaper_wait_seconds=0,
                )

            labels = [event[0] for event in events]
            self.assertLess(labels.index("wallpaper"), labels.index("appearance"))
            waybar_index = next(
                i for i, event in enumerate(events)
                if event[0] == "run" and event[1][:4] == [
                    "systemctl", "--user", "restart", "arch-hyprland-waybar.service"
                ]
            )
            self.assertGreater(waybar_index, labels.index("appearance"))
            ensure.assert_called_once()
            apply.assert_called_once_with("dark", root=ROOT)
            self.assertEqual(result["status"], "started")

    def test_toolkit_environment_reaches_user_services_and_dbus_activation(self):
        with tempfile.TemporaryDirectory() as temporary:
            home, _config = self._home(temporary)
            commands = []

            environment = {
                "WAYLAND_DISPLAY": "wayland-test",
                "XDG_RUNTIME_DIR": temporary,
                "HYPRLAND_INSTANCE_SIGNATURE": "hyprland-test",
                "DBUS_SESSION_BUS_ADDRESS": "unix:path=/tmp/dbus-test",
                "XDG_CURRENT_DESKTOP": "Hyprland",
                "GDK_BACKEND": "wayland,x11",
                "SDL_VIDEO_DRIVER": "wayland,x11",
                "SDL_VIDEO_WAYLAND_MODE_EMULATION": "1",
                "SDL_VIDEO_WAYLAND_SCALE_TO_DISPLAY": "1",
                "QT_QPA_PLATFORMTHEME": "qt5ct:qt6ct",
                "XCURSOR_THEME": "Ouroboros-Cursor",
                "XCURSOR_SIZE": "30",
                "XCURSOR_PATH": "/home/test/.local/share/icons:/home/test/.icons:/usr/share/icons",
                "HYPRCURSOR_THEME": "Ouroboros-Cursor",
                "HYPRCURSOR_SIZE": "30",
            }

            def fake_optional(command, runner, timeout=12):
                commands.append(list(command))
                return True

            ensure_patch, appearance_patch = self._appearance_patches([])
            with (
                patch.dict(startup.os.environ, environment),
                patch.object(startup, "_prepare_wallpaper", return_value="ready"),
                ensure_patch,
                appearance_patch,
                patch.object(startup, "_run_optional", side_effect=fake_optional),
                patch.object(startup, "_launch", return_value=True),
                patch.object(startup, "_log"),
            ):
                startup.run_startup(
                    home=home, project_root=ROOT,
                    wallpaper_directories=[], wallpaper_wait_seconds=0,
                )

            service_import = next(
                command for command in commands
                if command[:3] == ["systemctl", "--user", "import-environment"]
            )
            dbus_import = next(
                command for command in commands
                if command[:2] == ["dbus-update-activation-environment", "--systemd"]
            )
            for name in (
                "GDK_BACKEND", "SDL_VIDEO_DRIVER", "SDL_VIDEO_WAYLAND_MODE_EMULATION",
                "SDL_VIDEO_WAYLAND_SCALE_TO_DISPLAY", "QT_QPA_PLATFORMTHEME",
                "XCURSOR_THEME", "XCURSOR_SIZE", "XCURSOR_PATH",
                "HYPRCURSOR_THEME", "HYPRCURSOR_SIZE",
            ):
                with self.subTest(variable=name):
                    self.assertIn(name, service_import)
                    self.assertIn(name, dbus_import)

    def test_waybar_has_direct_fallback_when_systemd_service_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            home, config = self._home(temporary)
            launched = []

            def fake_optional(command, runner, timeout=12):
                if command[:4] == [
                    "systemctl", "--user", "restart", "arch-hyprland-waybar.service"
                ]:
                    return False
                return True

            def fake_launch(command, *, which, launcher):
                launched.append(list(command))
                return True

            ensure_patch, appearance_patch = self._appearance_patches([])
            with (
                patch.object(startup, "_prepare_wallpaper", return_value="ready"),
                ensure_patch,
                appearance_patch,
                patch.object(startup, "_run_optional", side_effect=fake_optional),
                patch.object(startup, "_launch", side_effect=fake_launch),
                patch.object(startup, "_log"),
            ):
                result = startup.run_startup(
                    home=home, project_root=ROOT,
                    wallpaper_directories=[], wallpaper_wait_seconds=0,
                )
            waybar = next(command for command in launched if command[0] == "waybar")
            self.assertEqual(waybar, [
                "waybar", "--config", str(config / "config.jsonc"),
                "--style", str(config / "style.css"),
            ])
            self.assertEqual(result["status"], "started")

    def test_wallpaper_failure_does_not_block_waybar_or_autostart(self):
        with tempfile.TemporaryDirectory() as temporary:
            home, _config = self._home(temporary)
            launched = []

            def fake_launch(command, *, which, launcher):
                launched.append(list(command))
                return True

            ensure_patch, appearance_patch = self._appearance_patches([])
            with (
                patch.object(startup, "_prepare_wallpaper",
                             side_effect=startup.engine.WallpaperError("SSD not mounted")),
                ensure_patch,
                appearance_patch,
                patch.object(startup, "_run_optional", return_value=True),
                patch.object(startup, "_launch", side_effect=fake_launch),
                patch.object(startup, "_log"),
            ):
                result = startup.run_startup(
                    home=home, project_root=ROOT,
                    wallpaper_directories=[], wallpaper_wait_seconds=0,
                )
            self.assertEqual(result["status"], "started")
            self.assertTrue(any(command[0] == "firefox" for command in launched))
            self.assertTrue(any("wallpaper setup failed" in report for report in result["reports"]))

    def test_missing_waybar_files_are_reported_but_other_autostarts_continue(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            launched = []

            def fake_launch(command, *, which, launcher):
                launched.append(list(command))
                return True

            ensure_patch, appearance_patch = self._appearance_patches([])
            with (
                patch.object(startup, "_prepare_wallpaper", return_value="ready"),
                ensure_patch,
                appearance_patch,
                patch.object(startup, "_run_optional", return_value=True),
                patch.object(startup, "_launch", side_effect=fake_launch),
                patch.object(startup, "_log"),
            ):
                result = startup.run_startup(
                    home=home, project_root=ROOT,
                    wallpaper_directories=[], wallpaper_wait_seconds=0,
                )
            self.assertEqual(result["status"], "partial")
            self.assertTrue(any(command[0] == "firefox" for command in launched))
            self.assertTrue(any("Waybar config.jsonc or style.css is missing" in report
                                for report in result["reports"]))

    def test_recovers_a_rotation_previously_paused_by_an_unmounted_wallpaper_volume(self):
        import json

        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            folder = home / "Wallpapers Sun"
            folder.mkdir()
            image = folder / "saved.png"
            image.write_bytes(b"image")
            saved = dict(
                startup.engine.defaults(),
                folder=str(folder),
                current=str(image),
                active=False,
                next_change=0,
                last_error="Rotation paused: selected folder is unavailable.",
            )
            raw = (json.dumps(saved) + "\n").encode("utf-8")
            with (
                patch.object(startup.engine, "_read", return_value=raw),
                patch.object(startup, "_wait_for_image_folder", return_value=folder.resolve()),
                patch.object(startup.engine, "load_preferences", return_value=saved),
                patch.object(startup.engine, "restore_current", return_value=True),
                patch.object(startup.engine, "set_rotation_active") as resume,
            ):
                report = startup._prepare_wallpaper(
                    home, directories=[folder], wait_seconds=0,
                    sleep=lambda _seconds: None, monotonic=lambda: 0.0,
                )
            resume.assert_called_once_with(True, home)
            self.assertIn("rotation preference", report)

    def test_wallpaper_mount_wait_finds_existing_local_images(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / "Wallpapers Sun"
            folder.mkdir()
            (folder / "wallpaper.png").write_bytes(b"image")
            found = startup._wait_for_image_folder(
                [folder], wait_seconds=0,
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
                    home, directories=[folder], wait_seconds=0,
                    sleep=lambda _seconds: None, monotonic=lambda: 0.0,
                )
            self.assertIn("one-minute", result)
            initialize.assert_called_once_with(home=home, directories=[folder.resolve()])


if __name__ == "__main__":
    unittest.main()
