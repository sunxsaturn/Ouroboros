from pathlib import Path
import json, subprocess, sys, tempfile, unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from settings import updates  # noqa: E402

class FakeResponse:
    def __init__(self,value): self.data=json.dumps(value).encode()
    def __enter__(self): return self
    def __exit__(self,*args): return False
    def read(self,limit=-1): return self.data

class UpdateChecksTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        (self.root/"VERSION").write_text("1.0.0-beta.1\n",encoding="utf-8")
    def tearDown(self): self.temp.cleanup()
    def test_version_comparison(self):
        self.assertEqual(updates.compare_versions("0.1.0-alpha.96","0.1.0-alpha.97"),1)
        self.assertEqual(updates.compare_versions("0.1.0-alpha.110.5","1.0.0-beta.1"),1)
        self.assertEqual(updates.compare_versions("1.0.0-beta.9","1.0.0-beta.10"),1)
        self.assertEqual(updates.compare_versions("1.0.0-beta.10","1.0.0"),1)
        self.assertEqual(updates.compare_versions("1.0.0-beta.10","1.0.0-beta.2"),-1)
        self.assertEqual(updates.compare_versions("0.1.0-alpha.96","0.1.0"),1)
        self.assertEqual(updates.compare_versions("0.2.0","0.1.9"),-1)
        self.assertIsNone(updates.compare_versions("unknown","0.1.0"))
        self.assertIsNone(updates._version_parts("1.0.0-beta.01"))

    def test_local_multi_part_alpha_version_is_supported(self):
        value = "0.1.0-alpha.110.5"
        (self.root/"VERSION").write_text(value + "\n",encoding="utf-8")
        self.assertEqual(updates._read_local_version(self.root),value)

    def test_release_selection_uses_semver_not_publication_timestamp(self):
        (self.root/"VERSION").write_text("1.0.0-beta.1\n",encoding="utf-8")
        release=[
            {"tag_name":"1.0.0-beta.10","name":"Beta 10","body":"","published_at":"2026-11-30T00:00:00Z",
             "html_url":"https://github.com/sunxsaturn/Ouroboros/releases/tag/1.0.0-beta.10"},
            {"tag_name":"1.0.0-beta.2","name":"Beta 2","body":"","published_at":"2026-12-01T00:00:00Z",
             "html_url":"https://github.com/sunxsaturn/Ouroboros/releases/tag/1.0.0-beta.2"},
        ]
        result=updates.check_project_release(self.root,opener=lambda *a,**k:FakeResponse(release))
        self.assertEqual(result["latest_version"],"1.0.0-beta.10")
        self.assertEqual(result["status"],"update_available")
    def test_project_release_update(self):
        release=[{"tag_name":"1.0.0-beta.2","name":"Beta 2","body":"Release notes","prerelease":True,
                  "published_at":"2026-12-01T03:00:00Z",
                  "html_url":"https://github.com/sunxsaturn/Ouroboros/releases/tag/1.0.0-beta.2"}]
        result=updates.check_project_release(self.root,opener=lambda *a,**k:FakeResponse(release))
        self.assertEqual(result["status"],"update_available")
        self.assertEqual(result["current_version"],"1.0.0-beta.1")
    def test_arch_no_updates_uses_checkupdates(self):
        calls=[]
        def runner(argv,**kwargs):
            calls.append((argv,kwargs)); return subprocess.CompletedProcess(argv,2,stdout="",stderr="")
        with patch.object(updates.shutil,"which",return_value="/usr/bin/checkupdates"):
            result=updates.check_arch_updates(runner)
        self.assertEqual(result["status"],"none")
        self.assertEqual(calls[0][0][1:],["--nocolor"])
        self.assertFalse(calls[0][1]["shell"])
    def test_arch_updates_parsed(self):
        def runner(argv,**kwargs):
            self.assertEqual(argv[1:],["--nocolor"]); self.assertFalse(kwargs["shell"])
            return subprocess.CompletedProcess(argv,0,stdout="linux 6.12 -> 6.13\nwaybar 0.12 -> 0.13\n",stderr="")
        with patch.object(updates.shutil,"which",return_value="/usr/bin/checkupdates"):
            result=updates.check_arch_updates(runner)
        self.assertEqual(result["status"],"updates")
        self.assertEqual([x["name"] for x in result["items"]],["linux","waybar"])
    def test_missing_checkupdates_does_not_fall_back_to_live_pacman(self):
        with patch.object(updates.shutil,"which",return_value=None):
            result=updates.check_arch_updates()
        self.assertEqual(result["status"],"unavailable")
        self.assertIn("not installed",result["message"])
    def test_flatpak_updates_check_both_user_and_system_installations(self):
        calls = []
        def runner(argv, **kwargs):
            calls.append(list(argv))
            self.assertFalse(kwargs["shell"])
            scope = argv[1]
            output = (
                "org.mozilla.firefox\t128.1\tflathub\n"
                if scope == "--user"
                else "org.freedesktop.Platform\t24.08\tflathub\n"
            )
            return subprocess.CompletedProcess(argv, 0, stdout=output, stderr="")
        with patch.object(updates.shutil, "which", return_value="/usr/bin/flatpak"):
            result = updates.check_flatpak_updates(runner)
        self.assertEqual(calls, [
            ["/usr/bin/flatpak", "--user", "remote-ls", "--updates", "--columns=application,version,origin"],
            ["/usr/bin/flatpak", "--system", "remote-ls", "--updates", "--columns=application,version,origin"],
        ])
        self.assertEqual(result["status"], "updates")
        self.assertEqual({item["installation"] for item in result["items"]}, {"user", "system"})
        self.assertEqual({item["application"] for item in result["items"]}, {
            "org.mozilla.firefox", "org.freedesktop.Platform",
        })
    def test_combined_report_is_read_only_and_checks_each_source(self):
        release=[{"tag_name":"1.0.0-beta.1","name":"same","body":"",
                  "published_at":"2026-12-01T02:00:00Z",
                  "html_url":"https://github.com/sunxsaturn/Ouroboros/releases"}]
        def runner(argv,**kwargs):
            code=2 if argv[0].endswith("checkupdates") else 0
            return subprocess.CompletedProcess(argv,code,stdout="",stderr="")
        with patch.object(updates.shutil,"which",side_effect=lambda name,path=None:f"/usr/bin/{name}"):
            report=updates.check_updates(self.root,runner=runner,opener=lambda *a,**k:FakeResponse(release))
        self.assertTrue(report["read_only"])
        self.assertFalse(report["apply_supported"])
        self.assertEqual(report["project"]["status"],"up_to_date")
        self.assertEqual(report["arch"]["status"],"none")
        self.assertEqual(report["flatpak"]["status"],"none")

    def test_auto_download_preference_defaults_off_and_persists(self):
        home = self.root / "home"
        home.mkdir()
        with patch.object(Path, "home", return_value=home), patch.dict(
            updates.os.environ, {"XDG_CONFIG_HOME": str(home / ".config")}
        ):
            self.assertFalse(updates.get_auto_download_enabled())
            self.assertTrue(updates.set_auto_download_enabled(True))
            self.assertTrue(updates.get_auto_download_enabled())
            self.assertFalse(updates.set_auto_download_enabled(False))
            self.assertFalse(updates.get_auto_download_enabled())

    def test_auto_download_preference_rejects_a_symlink(self):
        home = self.root / "home"
        home.mkdir()
        config = home / ".config" / "arch-hyprland-desktop"
        config.mkdir(parents=True)
        outside = self.root / "outside.json"
        outside.write_text('{"schema": 1, "auto_download": true}', encoding="utf-8")
        (config / "updates.json").symlink_to(outside)
        with patch.object(Path, "home", return_value=home), patch.dict(
            updates.os.environ, {"XDG_CONFIG_HOME": str(home / ".config")}
        ):
            with self.assertRaises(updates.UpdateCheckError):
                updates.get_auto_download_enabled()

    def test_download_updates_uses_only_download_or_no_deploy_commands(self):
        calls = []
        executables = {
            "pkexec": "/usr/bin/pkexec",
            "bash": "/usr/bin/bash",
            "checkupdates": "/usr/bin/checkupdates",
            "flatpak": "/usr/bin/flatpak",
        }

        def which(name, path=None):
            return executables.get(name)

        def runner(argv, **kwargs):
            calls.append((list(argv), kwargs))
            self.assertFalse(kwargs["shell"])
            self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
            return subprocess.CompletedProcess(argv, 0, stdout="downloaded objects", stderr="")

        with patch.object(updates.shutil, "which", side_effect=which):
            report = updates.download_updates(runner)

        self.assertEqual(report["status"], "downloaded")
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[0][0], [
            "/usr/bin/pkexec", "/usr/bin/bash", "-c",
            'work="$(mktemp -d /run/ouroboros-checkupdates.XXXXXXXX)" || exit 1\n'
            'trap \'rm -rf -- "$work"\' EXIT\n'
            'CHECKUPDATES_DB="$work" "$1" "$2"\n'
            'status=$?\n'
            'exit "$status"',
            "ouroboros-checkupdates", "/usr/bin/checkupdates", "--download",
        ])
        self.assertIn("mktemp -d /run/", calls[0][0][3])
        self.assertIn('CHECKUPDATES_DB="$work"', calls[0][0][3])
        self.assertIn('trap \'rm -rf -- "$work"\' EXIT', calls[0][0][3])
        self.assertEqual(calls[1][0], [
            "/usr/bin/flatpak", "--user", "update", "--no-deploy",
            "--assumeyes", "--noninteractive",
        ])
        self.assertEqual(calls[2][0], [
            "/usr/bin/pkexec", "/usr/bin/flatpak", "--system", "update", "--no-deploy",
            "--assumeyes", "--noninteractive",
        ])
        for argv, _kwargs in calls:
            self.assertNotIn("install", argv)
            self.assertNotIn("upgrade", argv)
        self.assertTrue(all("--no-deploy" in argv for argv, _kwargs in calls[1:]))

    def test_flatpak_download_failure_keeps_stdout_and_stderr(self):
        with patch.object(updates.shutil, "which", return_value="/usr/bin/flatpak"):
            result = updates._run_download_action(
                ["flatpak", "--system", "update", "--no-deploy"],
                runner=lambda command, **kwargs: subprocess.CompletedProcess(
                    command, 1,
                    stdout="Updating app/com.heroicgameslauncher.hgl/x86_64/stable",
                    stderr="error: Permission denied while updating the system installation",
                ),
            )
        self.assertEqual(result["status"], "error")
        self.assertIn("Updating app/com.heroicgameslauncher.hgl", result["message"])
        self.assertIn("Permission denied", result["message"])

    def test_download_updates_reports_missing_tools_without_falling_back_to_pacman(self):
        with patch.object(updates.shutil, "which", return_value=None):
            report = updates.download_updates()
        self.assertEqual(report["status"], "partial")
        self.assertEqual(report["sources"]["arch"]["status"], "unavailable")
        self.assertEqual(report["sources"]["flatpak_user"]["status"], "unavailable")
        self.assertEqual(report["sources"]["flatpak_system"]["status"], "unavailable")

    def test_checkupdates_download_exit_two_means_no_packages_to_download(self):
        argv = ["/usr/bin/checkupdates", "--download"]
        with patch.object(updates.shutil, "which", return_value="/usr/bin/checkupdates"):
            result = updates._run_download_action(
                ["checkupdates", "--download"],
                runner=lambda command, **kwargs: subprocess.CompletedProcess(command, 2, stdout="", stderr=""),
            )
        self.assertEqual(result["status"], "none")

    def test_waybar_indicator_is_icon_only_and_reports_updates(self):
        from io import StringIO
        report = {
            "project": {"status": "update_available", "message": "Project update available."},
            "arch": {"status": "none", "message": "No Arch updates."},
            "flatpak": {"status": "none", "message": "No Flatpak updates."},
        }
        output = StringIO()
        with patch.object(updates, "check_updates", return_value=report), patch("sys.stdout", output):
            self.assertEqual(updates.main(["--indicator"]), 0)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["text"], "↑")
        self.assertIn("updates are available", payload["tooltip"].lower())
        self.assertEqual(payload["class"], "updates-available")

    def test_waybar_indicator_reports_unavailable_sources_without_panel_text(self):
        from io import StringIO
        report = {
            "project": {"status": "unavailable", "message": "offline"},
            "arch": {"status": "none", "message": "No Arch updates."},
            "flatpak": {"status": "none", "message": "No Flatpak updates."},
        }
        output = StringIO()
        with patch.object(updates, "check_updates", return_value=report), patch("sys.stdout", output):
            self.assertEqual(updates.main(["--indicator"]), 0)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["text"], "!")
        self.assertEqual(payload["class"], "updates-warning")
        self.assertNotIn("offline", payload["text"])

if __name__=="__main__": unittest.main()
