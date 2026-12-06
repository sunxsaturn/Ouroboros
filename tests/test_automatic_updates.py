from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts/maintenance/automatic-updates.py"
SPEC = importlib.util.spec_from_file_location("ouroboros_automatic_updates", SOURCE)
assert SPEC is not None and SPEC.loader is not None
automatic = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(automatic)


class AutomaticUpdateTests(unittest.TestCase):
    def test_system_scope_runs_pacman_and_continues_after_individual_flatpak_failures(self):
        calls = []
        outputs = [
            subprocess.CompletedProcess(["pacman"], 0, "there is nothing to do", ""),
            subprocess.CompletedProcess(["flatpak", "list"], 0,
                "app/com.heroicgameslauncher.hgl/x86_64/stable\n"
                "app/org.example.Editor/x86_64/stable\n"
                "runtime/org.freedesktop.Platform/x86_64/24.08\n"
                "malformed-ref\n", ""),
            subprocess.CompletedProcess(["flatpak", "update"], 1, "Updating Heroic", "remote unavailable"),
            subprocess.CompletedProcess(["flatpak", "update"], 0, "Installing Editor update", ""),
            subprocess.CompletedProcess(["flatpak", "update"], 0, "Nothing to do", ""),
        ]

        def runner(argv, **kwargs):
            calls.append((list(argv), kwargs))
            self.assertFalse(kwargs["shell"])
            self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
            return outputs.pop(0)

        def which(name, path=None):
            return { "pacman": "/usr/bin/pacman", "flatpak": "/usr/bin/flatpak" }.get(name)

        report = automatic.run_scope("system", runner=runner, which=which)
        self.assertEqual(report["scope"], "system")
        self.assertEqual(report["status"], "partial")
        self.assertEqual(len(calls), 5)
        self.assertEqual(calls[0][0], ["/usr/bin/pacman", "-Syu", "--noconfirm"])
        self.assertEqual(calls[1][0], ["/usr/bin/flatpak", "--system", "list", "--columns=ref"])
        self.assertEqual(calls[2][0][-1], "app/com.heroicgameslauncher.hgl/x86_64/stable")
        self.assertEqual(calls[3][0][-1], "app/org.example.Editor/x86_64/stable")
        self.assertEqual(calls[4][0][-1], "runtime/org.freedesktop.Platform/x86_64/24.08")
        refs = report["results"]["flatpak_system"]["refs"]
        self.assertEqual([item["status"] for item in refs], ["failed", "completed", "no_updates"])
        self.assertIn("remote unavailable", refs[0]["message"])
        self.assertFalse(report["reboot_required"])

    def test_user_scope_updates_only_user_flatpak_refs(self):
        calls = []
        outputs = [
            subprocess.CompletedProcess(["flatpak", "list"], 0,
                "app/org.example.Game/x86_64/stable\n", ""),
            subprocess.CompletedProcess(["flatpak", "update"], 0, "Nothing to do", ""),
        ]

        def runner(argv, **kwargs):
            calls.append(list(argv))
            return outputs.pop(0)

        report = automatic.run_scope(
            "user",
            runner=runner,
            which=lambda name, path=None: "/usr/bin/flatpak" if name == "flatpak" else None,
        )
        self.assertEqual(report["status"], "no_updates")
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0], ["/usr/bin/flatpak", "--user", "list", "--columns=ref"])
        self.assertEqual(calls[1][-1], "app/org.example.Game/x86_64/stable")
        self.assertTrue(all("pacman" not in " ".join(argv) for argv in calls))

    def test_invalid_flatpak_refs_are_never_passed_to_a_command(self):
        calls = []
        outputs = [
            subprocess.CompletedProcess(["flatpak", "list"], 0,
                "../etc/passwd\napp/valid.id/x86_64/stable;touch-pwned\n", ""),
        ]

        def runner(argv, **kwargs):
            calls.append(list(argv))
            return outputs.pop(0)

        result = automatic.update_flatpak_scope(
            "--system",
            runner=runner,
            which=lambda name, path=None: "/usr/bin/flatpak",
        )
        self.assertEqual(result["status"], "no_updates")
        self.assertEqual(len(calls), 1)
        self.assertEqual(result["refs"], [])

    def test_flatpak_ref_listing_failure_is_reported_without_shell_fallback(self):
        calls = []

        def runner(argv, **kwargs):
            calls.append(list(argv))
            return subprocess.CompletedProcess(argv, 1, "", "Flatpak system installation unavailable")

        result = automatic.update_flatpak_scope(
            "--system",
            runner=runner,
            which=lambda name, path=None: "/usr/bin/flatpak",
        )
        self.assertEqual(result["status"], "failed")
        self.assertIn("Flatpak system installation unavailable", result["message"])
        self.assertEqual(len(calls), 1)

    def test_missing_flatpak_is_isolated_from_arch_updates(self):
        calls = []

        def runner(argv, **kwargs):
            calls.append(list(argv))
            return subprocess.CompletedProcess(argv, 0, "there is nothing to do", "")

        report = automatic.run_scope(
            "system",
            runner=runner,
            which=lambda name, path=None: "/usr/bin/pacman" if name == "pacman" else None,
        )
        self.assertEqual(report["status"], "partial")
        self.assertEqual(report["results"]["arch"]["status"], "no_updates")
        self.assertEqual(report["results"]["flatpak_system"]["status"], "unavailable")
        self.assertEqual(len(calls), 1)

    def test_auto_update_report_is_atomically_written_with_scope_permissions(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary) / "updates"
            report = {
                "schema": 1,
                "scope": "user",
                "completed_at": "2026-12-06T12:00:00+00:00",
                "status": "no_updates",
                "results": {},
                "reboot_required": False,
            }
            path = automatic._publish_report(directory, report, os.getuid(), 0o600)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), report)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(path.stat().st_uid, os.getuid())
            self.assertEqual(list(directory.glob(".latest-*")), [])

    def test_symlinked_report_target_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary) / "updates"
            directory.mkdir()
            outside = Path(temporary) / "outside.json"
            outside.write_text("{}", encoding="utf-8")
            (directory / "latest-user.json").symlink_to(outside)
            with self.assertRaises(automatic.AutoUpdateError):
                automatic._publish_report(
                    directory,
                    {
                        "schema": 1, "scope": "user", "completed_at": "now",
                        "status": "no_updates", "results": {}, "reboot_required": False,
                    },
                    os.getuid(),
                    0o600,
                )
            self.assertEqual(outside.read_text(encoding="utf-8"), "{}")

    def test_system_service_and_timers_are_unattended_and_do_not_reboot(self):
        service = (ROOT / "systemd/ouroboros-auto-update.service").read_text(encoding="utf-8")
        timer = (ROOT / "systemd/ouroboros-auto-update.timer").read_text(encoding="utf-8")
        user_service = (ROOT / "systemd/user/arch-hyprland-auto-update-user.service").read_text(encoding="utf-8")
        user_timer = (ROOT / "systemd/user/arch-hyprland-auto-update-user.timer").read_text(encoding="utf-8")
        self.assertIn("ExecStart=/usr/bin/python3 /usr/lib/ouroboros/automatic-updates.py --system", service)
        self.assertIn("OnCalendar=", timer)
        self.assertIn("Persistent=true", timer)
        self.assertIn("--user", user_service)
        self.assertIn("OnCalendar=", user_timer)
        self.assertIn("Persistent=true", user_timer)
        installer = (ROOT / "scripts/install/install-auto-updates.sh").read_text(encoding="utf-8")
        self.assertIn("systemctl is-enabled --quiet ouroboros-auto-update.timer", installer)
        self.assertIn("systemctl is-active --quiet ouroboros-auto-update.timer", installer)
        self.assertIn('"reboot_required": False', SOURCE.read_text(encoding="utf-8"))
        self.assertNotIn("systemctl reboot", SOURCE.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
