from pathlib import Path
import os, random, sys, tempfile, unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from wallpaper import engine  # noqa: E402

class WallpaperEngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.home=Path(self.tmp.name)/"home"; self.home.mkdir()
        self.config=self.home/".config"; self.folder=self.home/"Wallpapers"; self.folder.mkdir()
        self.env=patch.dict(os.environ,{"HOME":str(self.home),"XDG_CONFIG_HOME":str(self.config),
             "XDG_DATA_HOME":str(self.home/".local"/"share"),
             "WAYLAND_DISPLAY":"wayland-1","XDG_RUNTIME_DIR":str(self.home/"runtime")})
        self.env.start(); self.addCleanup(self.env.stop)
    def tearDown(self): self.tmp.cleanup()
    def test_first_login_selects_known_library_and_enables_15_minute_rotation(self):
        image = self.folder / "first.png"
        image.write_bytes(b"image")
        with patch.object(engine, "set_rotation_active", return_value=engine.defaults()) as activate:
            self.assertTrue(engine.initialize_default_library(
                home=self.home, directories=[self.folder]
            ))
        saved = engine.load_preferences(self.home)
        self.assertEqual(saved["folder"], str(self.folder.resolve()))
        self.assertEqual(saved["interval_seconds"], 900)
        self.assertEqual(saved["order"], "random")
        activate.assert_called_once_with(True, self.home)

    def test_first_login_does_not_override_existing_wallpaper_preferences(self):
        existing = engine.defaults()
        engine.save_preferences(existing, self.home)
        candidate = self.home / "Pictures"
        candidate.mkdir()
        (candidate / "desktop.png").write_bytes(b"image")
        with patch.object(engine, "set_rotation_active") as activate:
            self.assertFalse(engine.initialize_default_library(
                home=self.home, directories=[candidate]
            ))
        self.assertEqual(engine.load_preferences(self.home), existing)
        activate.assert_not_called()

    def test_startup_restore_reapplies_saved_image_without_advancing_rotation(self):
        image=self.folder/"saved.png"; image.write_bytes(b"image")
        original={
            **engine.defaults(),
            "folder":str(self.folder),
            "active":True,
            "current":str(image),
            "next_change":1234567890,
            "history":[str(self.folder/"previous.png")],
        }
        engine.save_preferences(original,self.home)
        calls=[]; query_failures={"remaining":2}
        def runner(argv,timeout=20):
            calls.append(argv)
            if argv[:2]==["awww","query"] and query_failures["remaining"]:
                query_failures["remaining"]-=1
                raise engine.WallpaperError("daemon is not ready")
        with patch.object(engine.time,"sleep") as sleep:
            self.assertTrue(engine.restore_current(
                home=self.home,runner=runner,attempts=4,retry_delay=0.25
            ))
        self.assertEqual(calls[0],["systemctl","--user","start","arch-hyprland-awww.service"])
        self.assertEqual(calls[1:4],[["awww","query"]]*3)
        self.assertEqual(calls[4][-1],str(image))
        self.assertEqual(sleep.call_count,2)
        saved=engine.load_preferences(self.home)
        self.assertEqual(saved["current"],str(image))
        self.assertEqual(saved["next_change"],1234567890)
        self.assertEqual(saved["history"],original["history"])
        self.assertTrue(saved["active"])

    def test_startup_restore_is_a_noop_without_a_saved_image(self):
        calls=[]
        self.assertFalse(engine.restore_current(home=self.home,runner=lambda argv,timeout=20:calls.append(argv)))
        self.assertEqual(calls,[])

    def test_scan_direct_regular_images_only(self):
        (self.folder/"one.png").write_bytes(b"x"); (self.folder/"two.JPG").write_bytes(b"x")
        (self.folder/"note.txt").write_text("x"); nested=self.folder/"nested"; nested.mkdir()
        (nested/"hidden.png").write_bytes(b"x"); (self.folder/"link.png").symlink_to(self.folder/"one.png")
        self.assertEqual([p.name for p in engine.scan_folder(self.folder)],["one.png","two.JPG"])
    def test_wallpaper_folder_on_an_external_data_volume_is_allowed(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / "Wallpapers"
            folder.mkdir()
            image = folder / "desktop.png"
            image.write_bytes(b"image")
            self.assertEqual(engine.validate_folder(folder), folder.resolve())
            self.assertEqual(engine.scan_folder(folder), [image])
    def test_invalid_interval_or_unknown_field_rejected(self):
        for n in (60,299,86401,True):
            with self.subTest(interval=n),self.assertRaises(engine.WallpaperError):
                engine.normalize(dict(engine.defaults(),interval_seconds=n))
        with self.assertRaises(engine.WallpaperError):
            engine.normalize(dict(engine.defaults(),shell_command="touch /tmp/no"))
    def test_prohibited_hues_use_image_derived_neutral_fallback(self):
        pixels=[(255,220,0),(255,110,0),(139,69,19)]*20
        palette=engine.palette_from_pixels(pixels,"dark")
        self.assertEqual(palette,engine.palette_from_pixels(pixels,"dark"))
        self.assertTrue(palette["fallback_used"])
        accent=engine._rgb(palette["accent"])
        secondary=engine._rgb(palette["secondary"])
        self.assertEqual(accent[0],accent[1])
        self.assertEqual(accent[1],accent[2])
        self.assertEqual(secondary[0],secondary[1])
        self.assertEqual(secondary[1],secondary[2])
        brighter=engine.palette_from_pixels([(255,220,0)]*20,"dark")
        darker=engine.palette_from_pixels([(139,69,19)]*20,"dark")
        self.assertNotEqual(brighter["accent"],darker["accent"])
        self.assertNotIn("#7567d6",palette.values())
        self.assertNotIn("#4f78c9",palette.values())

    def test_single_eligible_wallpaper_color_is_not_paired_with_a_fixed_hue(self):
        palette=engine.palette_from_pixels([(200,30,50)]*20,"dark")
        self.assertFalse(palette["fallback_used"])
        self.assertEqual(palette["accent"],palette["secondary"])
    def test_eligible_hues_produce_readable_foreground(self):
        for color in ((200,30,50),(30,80,220),(120,60,190),(30,170,80)):
            with self.subTest(color=color):
                p=engine.palette_from_pixels([color]*10,"dark"); self.assertFalse(p["fallback_used"])
                self.assertGreaterEqual(engine._contrast(engine._rgb(p["accent"]),engine._rgb(p["accent_foreground"])),4.5)
    def test_save_load_round_trip(self):
        engine.save_preferences(dict(engine.defaults(),folder=str(self.folder)),self.home)
        self.assertEqual(engine.load_preferences(self.home)["folder"],str(self.folder))
    def test_apply_image_from_gallery_publishes_selected_wallpaper_and_palette(self):
        image = self.folder / "selected.png"
        image.write_bytes(b"selected image")
        engine.save_preferences(dict(engine.defaults(), folder=str(self.folder)), self.home)
        palette = engine.palette_from_pixels([(30, 80, 220)] * 10, "dark", str(image))
        calls = []

        def runner(argv):
            calls.append(argv)

        with patch.object(engine, "extract_palette", return_value=palette):
            with patch.object(engine.waybar_settings, "apply_wallpaper_palette") as waybar_apply:
                with patch.object(engine.appearance, "apply_wallpaper_palette") as appearance_apply:
                    changed = engine.apply_image(image, self.home, now=1000, runner=runner)

        self.assertEqual(changed["current"], str(image))
        self.assertEqual(changed["next_change"], 1900)
        self.assertFalse(changed["active"])
        self.assertEqual(engine.load_palette(self.home)["accent"], palette["accent"])
        self.assertEqual([call[-1] for call in calls if call[0] == "awww"], [str(image)])
        waybar_apply.assert_called_once_with(palette, home=self.home)
        appearance_apply.assert_called_once_with(palette, root=engine.SCRIPT_ROOT.parent)

    def test_apply_image_rejects_files_outside_the_selected_folder(self):
        image = self.home / "outside.png"
        image.write_bytes(b"outside image")
        engine.save_preferences(dict(engine.defaults(), folder=str(self.folder)), self.home)
        with self.assertRaises(engine.WallpaperError):
            engine.apply_image(image, self.home)

    def test_random_does_not_repeat_current(self):
        images=[self.folder/x for x in ("a.png","b.png","c.png")]
        chosen=engine.choose_next(images,str(images[0]),"random",rng=random.Random(2))
        self.assertNotEqual(str(chosen),str(images[0]))
    def test_awww_failure_does_not_commit_current_image(self):
        image=self.folder/"one.png"; image.write_bytes(b"x"); prefs=dict(engine.defaults(),folder=str(self.folder)); calls=[]
        def runner(argv):
            calls.append(argv)
            if argv[0]=="awww": raise engine.WallpaperError("daemon failed")
        with patch.object(engine,"extract_palette",return_value=engine.palette_from_pixels([(30,80,220)]*10)), \
             patch.object(engine.waybar_settings,"apply_wallpaper_palette",return_value=False), \
             patch.object(engine.appearance,"apply_wallpaper_palette",return_value={}):
            with self.assertRaises(engine.WallpaperError): engine._apply_one(image,prefs,self.home,now=1000,runner=runner)
        self.assertEqual(calls[0][:4],["systemctl","--user","start","arch-hyprland-awww.service"])
        self.assertEqual(calls[1][:2],["awww","img"]); self.assertFalse(engine.preferences_path(self.home).exists())
    def test_due_timer_changes_wallpaper_and_its_accent_palette_together(self):
        import json

        first = self.folder / "01-red.png"
        second = self.folder / "02-blue.png"
        first.write_bytes(b"red image placeholder")
        second.write_bytes(b"blue image placeholder")
        preferences = dict(
            engine.defaults(),
            folder=str(self.folder),
            current=str(first),
            active=True,
            interval_seconds=900,
            next_change=900,
        )
        engine.save_preferences(preferences, self.home)
        old_palette = engine.palette_from_pixels([(200, 30, 50)] * 10, "dark", str(first))
        engine._write(
            engine.palette_path(self.home),
            (json.dumps(old_palette, sort_keys=True) + "\n").encode(),
        )
        next_palette = engine.palette_from_pixels([(30, 80, 220)] * 10, "dark", str(second))
        calls = []

        def runner(argv):
            calls.append(argv)

        with patch.object(engine, "extract_palette", return_value=next_palette):
            with patch.object(engine.waybar_settings, "apply_wallpaper_palette") as apply_palette:
                with patch.object(engine.appearance, "apply_wallpaper_palette") as apply_project_palette:
                    changed = engine.tick(self.home, now=900, runner=runner)

        self.assertTrue(changed)
        saved = engine.load_preferences(self.home)
        self.assertEqual(saved["current"], str(second))
        self.assertEqual(saved["next_change"], 1800)
        self.assertEqual(saved["interval_seconds"], 900)
        saved_palette = engine.load_palette(self.home)
        self.assertEqual(saved_palette["accent"], next_palette["accent"])
        self.assertNotEqual(saved_palette["accent"], old_palette["accent"])
        apply_palette.assert_called_once_with(next_palette, home=self.home)
        apply_project_palette.assert_called_once_with(next_palette, root=engine.SCRIPT_ROOT.parent)
        image_calls = [call for call in calls if call[0] == "awww"]
        self.assertEqual(len(image_calls), 1)
        self.assertEqual(image_calls[0][-1], str(second))

    def test_palette_consumer_failure_restores_previous_image_palette_and_rotation_state(self):
        import json
        first=self.folder/"01-last-known-good.png"
        second=self.folder/"02-candidate.png"
        first.write_bytes(b"known good"); second.write_bytes(b"candidate")
        original=dict(engine.defaults(),folder=str(self.folder),current=str(first),history=[],
                      active=True,interval_seconds=900,next_change=900)
        engine.save_preferences(original,self.home)
        old_palette=engine.palette_from_pixels([(200,30,50)]*10,"dark",str(first))
        new_palette=engine.palette_from_pixels([(30,80,220)]*10,"dark",str(second))
        engine._write(engine.palette_path(self.home),(json.dumps(old_palette,sort_keys=True)+"\n").encode())
        old_preferences_bytes=engine.preferences_path(self.home).read_bytes()
        calls=[]
        def runner(argv): calls.append(argv)
        appearance_calls=[]
        def appearance_apply(palette,root):
            appearance_calls.append(palette)
            if len(appearance_calls)==1:
                raise engine.appearance.AppearanceError("simulated consumer publication failure")
            return {}
        with patch.object(engine,"extract_palette",return_value=new_palette):
            with patch.object(engine.waybar_settings,"apply_wallpaper_palette") as waybar_apply:
                with patch.object(engine.appearance,"apply_wallpaper_palette",side_effect=appearance_apply):
                    with self.assertRaises(engine.WallpaperError):
                        engine._apply_one(second,original,self.home,now=1800,runner=runner)
        saved=engine.load_preferences(self.home)
        self.assertEqual(saved["current"],str(first))
        self.assertEqual(saved["next_change"],900)
        self.assertEqual(engine.preferences_path(self.home).read_bytes(),old_preferences_bytes)
        self.assertEqual(engine.load_palette(self.home)["accent"],old_palette["accent"])
        self.assertEqual([call[-1] for call in calls if call[0]=="awww"],[str(second),str(first)])
        self.assertEqual(waybar_apply.call_args_list[0].args[0]["accent"],new_palette["accent"])
        self.assertEqual(waybar_apply.call_args_list[-1].args[0]["accent"],old_palette["accent"])
        self.assertEqual(appearance_calls[0]["accent"],new_palette["accent"])
        self.assertEqual(appearance_calls[-1]["accent"],old_palette["accent"])

    def test_manual_wallpaper_change_recolors_arcana_icons_from_the_published_palette(self):
        image = self.folder / "accent.png"
        image.write_bytes(b"candidate")
        preferences = dict(engine.defaults(), folder=str(self.folder))
        palette = engine.palette_from_pixels([(30, 80, 220)] * 10)
        calls = []

        def runner(argv):
            calls.append(argv)

        with patch.object(engine, "extract_palette", return_value=palette):
            with patch.object(engine.waybar_settings, "apply_wallpaper_palette"):
                with patch.object(engine.appearance, "apply_wallpaper_palette"):
                    with patch.object(engine.brand_palette, "apply_wallpaper_palette") as icon_apply:
                        with patch.object(engine, "_sync_sddm_background", return_value=True):
                            result = engine._apply_one(
                                image, preferences, self.home, now=1000, runner=runner
                            )

        self.assertEqual(result["current"], str(image))
        icon_apply.assert_called_once_with(palette, home=self.home)
        self.assertEqual([call[0] for call in calls], ["systemctl", "awww"])

    def test_login_wallpaper_restore_reapplies_saved_arcana_icon_accent(self):
        import json

        image = self.folder / "saved.png"
        image.write_bytes(b"saved")
        preferences = dict(
            engine.defaults(),
            folder=str(self.folder),
            current=str(image),
            next_change=123456,
        )
        engine.save_preferences(preferences, self.home)
        palette = engine.palette_from_pixels([(30, 80, 220)] * 10)
        engine._write(
            engine.palette_path(self.home),
            (json.dumps(palette) + "\\n").encode("utf-8"),
        )
        calls = []

        def runner(argv):
            calls.append(argv)

        with patch.object(engine, "_sync_sddm_background", return_value=True):
            with patch.object(engine.brand_palette, "apply_wallpaper_palette") as icon_apply:
                self.assertTrue(
                    engine.restore_current(home=self.home, runner=runner, attempts=1)
                )

        icon_apply.assert_called_once_with(palette, home=self.home)
        self.assertEqual(calls[0], ["systemctl", "--user", "start", "arch-hyprland-awww.service"])
        self.assertEqual(calls[1], ["awww", "query"])
        self.assertEqual(calls[2][-1], str(image))

    def test_first_palette_publication_failure_does_not_commit_candidate_or_write_palette_state(self):
        image=self.folder/"first.png"; image.write_bytes(b"candidate")
        preferences=dict(engine.defaults(),folder=str(self.folder)); calls=[]
        def runner(argv): calls.append(argv)
        with patch.object(engine,"extract_palette",return_value=engine.palette_from_pixels([(30,80,220)]*10)):
            with patch.object(engine.waybar_settings,"apply_wallpaper_palette") as waybar_apply:
                with patch.object(engine.appearance,"apply_wallpaper_palette",side_effect=engine.appearance.AppearanceError("simulated failure")):
                    with self.assertRaises(engine.WallpaperError):
                        engine._apply_one(image,preferences,self.home,now=1000,runner=runner)
        self.assertFalse(engine.preferences_path(self.home).exists())
        self.assertFalse(engine.palette_path(self.home).exists())
        self.assertEqual([call[-1] for call in calls if call[0]=="awww"],[str(image)])
        self.assertGreaterEqual(waybar_apply.call_count,2)

    def test_unavailable_folder_persistently_pauses_rotation(self):
        preferences = dict(
            engine.defaults(),
            folder=str(self.folder),
            active=True,
            next_change=900,
            current=str(self.folder / "current.png"),
        )
        engine.save_preferences(preferences, self.home)
        unavailable = self.home / "Wallpapers-offline"
        self.folder.rename(unavailable)
        paused = engine.load_preferences(self.home)
        self.assertFalse(paused["active"])
        import json
        persisted = json.loads(engine.preferences_path(self.home).read_text(encoding="utf-8"))
        self.assertFalse(persisted["active"])
        self.assertEqual(paused["next_change"], 0)
        self.assertIn("Rotation paused:", paused["last_error"])
        import json
        saved = json.loads(engine.preferences_path(self.home).read_text(encoding="utf-8"))
        self.assertFalse(saved["active"])
        self.assertEqual(saved["next_change"], 0)

    def test_missing_folder_disables_the_rotation_timer_after_persistent_pause(self):
        preferences = dict(engine.defaults(), folder=str(self.folder), active=True, next_change=900)
        engine.save_preferences(preferences, self.home)
        unavailable = self.home / "Wallpapers-offline"
        self.folder.rename(unavailable)
        with patch.object(engine, "_run") as run:
            self.assertFalse(engine.tick(self.home, now=1000))
        run.assert_called_once_with(["systemctl", "--user", "disable", "--now", "arch-hyprland-wallpaper.timer"])
        saved = engine.load_preferences(self.home)
        self.assertFalse(saved["active"])
        self.assertEqual(saved["next_change"], 0)

    def test_clear_folder_removes_source_and_pauses_timer(self):
        preferences = dict(
            engine.defaults(),
            folder=str(self.folder),
            active=True,
            next_change=900,
            current=str(self.folder / "current.png"),
            history=[str(self.folder / "previous.png")],
        )
        engine.save_preferences(preferences, self.home)
        with patch.object(engine, "_run") as run:
            cleared = engine.clear_folder(self.home)
        self.assertEqual(cleared["folder"], "")
        self.assertFalse(cleared["active"])
        self.assertEqual(cleared["next_change"], 0)
        self.assertEqual(cleared["current"], "")
        self.assertEqual(cleared["history"], [])
        run.assert_called_once_with(["systemctl", "--user", "disable", "--now", "arch-hyprland-wallpaper.timer"])

    def test_paused_or_not_due_timer_is_noop(self):
        prefs=dict(engine.defaults(),folder=str(self.folder),active=False,next_change=100)
        engine.save_preferences(prefs,self.home); self.assertFalse(engine.tick(self.home,now=200))
        prefs["active"]=True; prefs["next_change"]=300; engine.save_preferences(prefs,self.home)
        self.assertFalse(engine.tick(self.home,now=200))

if __name__=="__main__": unittest.main()
