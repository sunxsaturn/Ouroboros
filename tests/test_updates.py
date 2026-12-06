from pathlib import Path
import json, os, subprocess, sys, tempfile, unittest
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

    def test_user_automatic_update_report_is_read_with_owner_and_schema_checks(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            state = home / ".local" / "state"
            reports = state / "ouroboros" / "automatic-updates"
            reports.mkdir(parents=True)
            payload = {
                "schema": 1,
                "scope": "user",
                "completed_at": "2026-12-06T12:00:00+00:00",
                "status": "partial",
                "results": {
                    "flatpak_user": {
                        "status": "partial",
                        "message": "One ref failed.",
                        "refs": [{"ref": "app/org.example.App/x86_64/stable", "status": "failed", "message": "offline"}],
                    }
                },
                "reboot_required": False,
            }
            report = reports / "latest-user.json"
            report.write_text(json.dumps(payload), encoding="utf-8")
            report.chmod(0o600)
            with patch.dict(os.environ, {"XDG_STATE_HOME": str(state)}, clear=False):
                history = updates.read_auto_update_history(home)
            self.assertIsNone(history["system"])
            self.assertEqual(history["user"]["status"], "partial")
            self.assertEqual(history["user"]["results"]["flatpak_user"]["refs"][0]["status"], "failed")

    def test_automatic_update_report_reader_rejects_symlinks_and_unsafe_modes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            report = root / "latest-user.json"
            valid = {
                "schema": 1, "scope": "user", "completed_at": "2026-12-06T12:00:00+00:00",
                "status": "no_updates", "results": {}, "reboot_required": False,
            }
            report.write_text(json.dumps(valid), encoding="utf-8")
            report.chmod(0o666)
            with self.assertRaises(updates.UpdateCheckError):
                updates._read_auto_update_report(report, os.getuid(), "user")
            report.chmod(0o600)
            self.assertEqual(updates._read_auto_update_report(report, os.getuid(), "user")["status"], "no_updates")
            outside = root / "outside.json"
            outside.write_text(json.dumps(valid), encoding="utf-8")
            outside.chmod(0o600)
            report.unlink()
            report.symlink_to(outside)
            with self.assertRaises(updates.UpdateCheckError):
                updates._read_auto_update_report(report, os.getuid(), "user")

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
