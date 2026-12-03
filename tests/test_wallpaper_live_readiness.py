from pathlib import Path
import os
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "ci"))
import check_wallpaper_live_session as probe


class WallpaperLiveReadinessTests(unittest.TestCase):
    def test_headless_runner_is_reported_as_not_exported_without_mutation(self):
        with tempfile.TemporaryDirectory() as temporary:
            with patch.dict(os.environ, {"XDG_RUNTIME_DIR": temporary}, clear=True):
                result = probe.collect()
        self.assertTrue(result["read_only"])
        self.assertFalse(result["session_detected"])
        self.assertEqual(result["status"], "session_not_exported")
        self.assertIn(
            "WAYLAND_DISPLAY is not exported; launch Wallpaper from the logged-in Hyprland desktop.",
            result["blockers"],
        )

    def test_runtime_directory_on_an_external_volume_is_not_path_blocked(self):
        with tempfile.TemporaryDirectory() as temporary:
            with patch.dict(os.environ, {"XDG_RUNTIME_DIR": temporary}, clear=True):
                result = probe.collect()
        self.assertEqual(result["status"], "session_not_exported")
        self.assertFalse(result["session_detected"])
        self.assertNotIn("unsafe_runtime_path", result["status"])

    def test_live_socket_check_requires_user_owned_wayland_and_hyprland_sockets(self):
        with tempfile.TemporaryDirectory() as temporary:
            runtime = Path(temporary)
            wayland = runtime / "wayland-1"
            hypr_dir = runtime / "hypr" / "test-signature"
            hypr_dir.mkdir(parents=True)
            wayland_socket = socket.socket(socket.AF_UNIX)
            hypr_socket = socket.socket(socket.AF_UNIX)
            try:
                wayland_socket.bind(str(wayland))
                hypr_socket.bind(str(hypr_dir / ".socket.sock"))
                env = {
                    "XDG_RUNTIME_DIR": str(runtime),
                    "WAYLAND_DISPLAY": "wayland-1",
                    "HYPRLAND_INSTANCE_SIGNATURE": "test-signature",
                }
                with patch.dict(os.environ, env, clear=True), \
                     patch.object(probe.shutil, "which", return_value=None):
                    result = probe.collect()
                self.assertTrue(result["session_detected"])
                self.assertEqual(result["status"], "diagnostic_incomplete")
            finally:
                wayland_socket.close()
                hypr_socket.close()


if __name__ == "__main__":
    unittest.main()
