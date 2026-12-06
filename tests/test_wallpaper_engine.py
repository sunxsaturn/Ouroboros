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
    def test_first_login_selects_known_library_and_enables_one_minute_rotation(self):
        image = self.folder / "first.png"
        image.write_bytes(b"image")
        with patch.object(engine, "set_rotation_active", return_value=engine.defaults()) as activate:
            self.assertTrue(engine.initialize_default_library(
                home=self.home, directories=[self.folder]
            ))
        saved = engine.load_preferences(self.home)
        self.assertEqual(saved["folder"], str(self.folder.resolve()))
        self.assertEqual(saved["interval_seconds"], 60)
        self.assertEqual(saved["order"], "random")
        activate.assert_called_once_with(True, self.home)

    def test_legacy_default_rotation_migrates_to_one_minute_and_keeps_custom_intervals(self):
        import json

        old_default = dict(
            engine.defaults(),
            schema=1,
            folder=str(self.folder),
            active=True,
            interval_seconds=900,
            next_change=1900,
        )
        path = engine.preferences_path(self.home)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(old_default), encoding="utf-8")
        with patch.object(engine.time, "time", return_value=1000):
            migrated = engine.load_preferences(self.home)
        self.assertEqual(migrated["schema"], 2)
        self.assertEqual(migrated["interval_seconds"], 60)
        self.assertEqual(migrated["next_change"], 1060)
        persisted = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(persisted["schema"], 2)
        self.assertEqual(persisted["interval_seconds"], 60)

        custom = dict(engine.defaults(), schema=1, interval_seconds=1800)
        engine.save_preferences(custom, self.home)
        self.assertEqual(engine.load_preferences(self.home)["interval_seconds"], 1800)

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
        for n in (0,59,86401,True):
            with self.subTest(interval=n),self.assertRaises(engine.WallpaperError):
                engine.normalize(dict(engine.defaults(),interval_seconds=n))
        self.assertEqual(
            engine.normalize(dict(engine.defaults(), interval_seconds=60))["interval_seconds"],
            60,
        )
        with self.assertRaises(engine.WallpaperError):
            engine.normalize(dict(engine.defaults(),shell_command="touch /tmp/no"))
    def test_prohibited_hues_use_image_derived_neutral_fallback(self):
        pixels=[(255,220,0),(255,110,0),(139,69,19),(217,52,155)]*20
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

    def test_wallpaper_accent_uses_the_dominant_allowed_family_not_tiny_speckles(self):
        import colorsys

        pixels = [(65, 120, 220)] * 200 + [(235, 25, 45)] * 8
        palette = engine.palette_from_pixels(pixels, "light")
        rgb = engine._rgb(palette["accent"])
        hue = colorsys.rgb_to_hsv(*(channel / 255 for channel in rgb))[0] * 360
        self.assertEqual(palette["mode"], "dark")
        self.assertFalse(palette["fallback_used"])
        self.assertEqual(engine._family(hue), "blue")
        self.assertEqual(palette["accent"], palette["secondary"])

    def test_secondary_accent_requires_a_meaningful_share_of_the_image(self):
        import colorsys

        dominant = [(65, 120, 220)] * 200
        meaningful = engine.palette_from_pixels(
            dominant + [(125, 55, 200)] * 75, "dark"
        )
        weak = engine.palette_from_pixels(
            dominant + [(235, 25, 45)] * 15, "dark"
        )
        accent_rgb = engine._rgb(meaningful["accent"])
        secondary_rgb = engine._rgb(meaningful["secondary"])
        accent_hue = colorsys.rgb_to_hsv(*(channel / 255 for channel in accent_rgb))[0] * 360
        secondary_hue = colorsys.rgb_to_hsv(*(channel / 255 for channel in secondary_rgb))[0] * 360
        self.assertEqual(engine._family(accent_hue), "blue")
        self.assertEqual(engine._family(secondary_hue), "purple")
        self.assertNotEqual(meaningful["accent"], meaningful["secondary"])
        self.assertEqual(weak["accent"], weak["secondary"])

    def test_single_eligible_wallpaper_color_is_not_paired_with_a_fixed_hue(self):
        palette=engine.palette_from_pixels([(213,43,32)]*20,"dark")
        self.assertFalse(palette["fallback_used"])
        self.assertEqual(palette["accent"],palette["secondary"])
    def test_eligible_hues_produce_readable_foreground(self):
        for color in ((213,43,32),(30,80,220),(120,60,190),(30,170,80),(32,174,181)):
            with self.subTest(color=color):
                p=engine.palette_from_pixels([color]*10,"dark"); self.assertFalse(p["fallback_used"])
                self.assertGreaterEqual(engine._contrast(engine._rgb(p["accent"]),engine._rgb(p["accent_foreground"])),4.5)
    def test_saturated_allowed_hues_remain_eligible_at_extreme_brightness(self):
        import colorsys

        samples = (
            ((255, 0, 0), "red"),
            ((0, 255, 0), "green"),
            ((0, 255, 255), "cyan"),
            ((0, 0, 255), "blue"),
            ((100, 0, 255), "purple"),
            ((24, 12, 80), "blue"),
        )
        for color, family in samples:
            with self.subTest(color=color):
                palette = engine.palette_from_pixels([color] * 20, "dark")
                self.assertFalse(palette["fallback_used"])
                rgb = engine._rgb(palette["accent"])
                hue = colorsys.rgb_to_hsv(*(channel / 255 for channel in rgb))[0] * 360
                self.assertEqual(engine._family(hue), family)

    def test_wallpaper_is_the_only_automatic_accent_source(self):
        self.assertFalse(hasattr(engine, "set_accent_color"))
        self.assertFalse(hasattr(engine, "clear_accent_color"))
        self.assertFalse(hasattr(engine, "accent_override_path"))
        self.assertFalse(hasattr(engine, "load_accent_override"))
        source = (ROOT / "scripts/wallpaper/engine.py").read_text(encoding="utf-8")
        self.assertNotIn("accent_override", source)
        self.assertIn("palette = extract_palette(image)", source)

    def test_save_load_round_trip(self):
        engine.save_preferences(dict(engine.defaults(),folder=str(self.folder)),self.home)
        self.assertEqual(engine.load_preferences(self.home)["folder"],str(self.folder))

    def test_apply_image_from_gallery_publishes_derived_palette(self):
        image = self.folder / "selected.png"
        image.write_bytes(b"selected image")
        engine.save_preferences(dict(engine.defaults(), folder=str(self.folder)), self.home)
        palette = engine.palette_from_pixels([(30, 80, 220)] * 10, "dark", str(image))
        calls = []

        def runner(argv):
            calls.append(argv)

        with patch.object(engine, "extract_palette", return_value=palette):
            with patch.object(engine, "_publish_palette_consumers", return_value=[]) as publish:
                changed = engine.apply_image(image, self.home, now=1000, runner=runner)

        self.assertEqual(changed["current"], str(image))
        self.assertEqual(changed["next_change"], 1060)
        self.assertFalse(changed["active"])
        self.assertEqual(engine.load_palette(self.home), palette)
        self.assertEqual([call[-1] for call in calls if call[0] == "awww"], [str(image)])
        publish.assert_called_once_with(palette, self.home)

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

    def test_due_timer_updates_palette_and_consumers_after_wallpaper_commit(self):
        first = self.folder / "01-red.png"
        second = self.folder / "02-blue.png"
        first.write_bytes(b"red image placeholder")
        second.write_bytes(b"blue image placeholder")
        preferences = dict(
            engine.defaults(), folder=str(self.folder), current=str(first),
            active=True, interval_seconds=900, next_change=900,
        )
        engine.save_preferences(preferences, self.home)
        palette = engine.palette_from_pixels([(30, 80, 220)] * 10, "dark", str(second))
        calls = []

        def runner(argv):
            calls.append(argv)

        with patch.object(engine, "extract_palette", return_value=palette) as extract:
            with patch.object(engine, "_publish_palette_consumers", return_value=[]) as publish:
                changed = engine.tick(self.home, now=900, runner=runner)

        self.assertTrue(changed)
        saved = engine.load_preferences(self.home)
        self.assertEqual(saved["current"], str(second))
        self.assertEqual(saved["next_change"], 1800)
        self.assertEqual(saved["interval_seconds"], 900)
        self.assertEqual(engine.load_palette(self.home), palette)
        self.assertEqual([call[-1] for call in calls if call[0] == "awww"], [str(second)])
        extract.assert_called_once_with(second)
        publish.assert_called_once_with(palette, self.home)

    def test_failed_wallpaper_state_commit_rolls_back_image_without_reloading_theme(self):
        import json
        first = self.folder / "01-last-known-good.png"
        second = self.folder / "02-candidate.png"
        first.write_bytes(b"known good")
        second.write_bytes(b"candidate")
        original = dict(engine.defaults(), folder=str(self.folder), current=str(first),
                        active=True, interval_seconds=900, next_change=900)
        engine.save_preferences(original, self.home)
        saved_palette = engine.palette_from_pixels([(200, 30, 50)] * 10, "dark", str(first))
        palette_bytes = (json.dumps(saved_palette, sort_keys=True) + "\n").encode()
        engine._write(engine.palette_path(self.home), palette_bytes)
        old_preferences_bytes = engine.preferences_path(self.home).read_bytes()
        calls = []

        def runner(argv):
            calls.append(argv)

        with patch.object(engine, "save_preferences", side_effect=engine.WallpaperError("simulated state commit failure")):
            with patch.object(engine.waybar_settings, "apply_wallpaper_palette") as waybar_apply:
                with patch.object(engine.appearance, "apply_wallpaper_palette") as appearance_apply:
                    with patch.object(engine.brand_palette, "apply_wallpaper_palette") as icons_apply:
                        with self.assertRaises(engine.WallpaperError):
                            engine._apply_one(second, original, self.home, now=1800, runner=runner)

        saved = engine.load_preferences(self.home)
        self.assertEqual(saved["current"], str(first))
        self.assertEqual(saved["next_change"], 900)
        self.assertEqual(engine.preferences_path(self.home).read_bytes(), old_preferences_bytes)
        self.assertEqual(engine.palette_path(self.home).read_bytes(), palette_bytes)
        self.assertEqual([call[-1] for call in calls if call[0] == "awww"], [str(second), str(first)])
        waybar_apply.assert_not_called()
        appearance_apply.assert_not_called()
        icons_apply.assert_not_called()

    def test_manual_wallpaper_change_recolors_the_desktop_after_commit(self):
        image = self.folder / "accent.png"
        image.write_bytes(b"candidate")
        preferences = dict(engine.defaults(), folder=str(self.folder))
        palette = engine.palette_from_pixels([(30, 80, 220)] * 10, "dark", str(image))
        calls = []

        def runner(argv):
            calls.append(argv)

        with patch.object(engine, "extract_palette", return_value=palette):
            with patch.object(engine, "_publish_palette_consumers", return_value=[]) as publish:
                with patch.object(engine, "_sync_sddm_background", return_value=True):
                    result = engine._apply_one(image, preferences, self.home, now=1000, runner=runner)

        self.assertEqual(result["current"], str(image))
        self.assertEqual(engine.load_palette(self.home), palette)
        publish.assert_called_once_with(palette, self.home)
        self.assertEqual([call[0] for call in calls], ["systemctl", "awww"])

    def test_login_wallpaper_restore_reapplies_the_saved_wallpaper_palette(self):
        image = self.folder / "saved.png"
        image.write_bytes(b"saved")
        preferences = dict(
            engine.defaults(), folder=str(self.folder), current=str(image),
            next_change=123456,
        )
        engine.save_preferences(preferences, self.home)
        palette = engine.palette_from_pixels([(30, 80, 220)] * 10, "dark", str(image))
        calls = []

        def runner(argv):
            calls.append(argv)

        with patch.object(engine, "extract_palette", return_value=palette):
            with patch.object(engine, "_publish_palette_consumers", return_value=[]) as publish:
                with patch.object(engine, "_sync_sddm_background", return_value=True):
                    self.assertTrue(engine.restore_current(home=self.home, runner=runner, attempts=1))

        self.assertEqual(engine.load_palette(self.home), palette)
        publish.assert_called_once_with(palette, self.home)
        self.assertEqual(calls[0], ["systemctl", "--user", "start", "arch-hyprland-awww.service"])
        self.assertEqual(calls[1], ["awww", "query"])
        self.assertEqual(calls[2][-1], str(image))

    def test_palette_extraction_failure_never_rolls_back_the_wallpaper(self):
        image = self.folder / "first.png"
        image.write_bytes(b"candidate")
        preferences = dict(engine.defaults(), folder=str(self.folder))
        calls = []

        def runner(argv):
            calls.append(argv)

        with patch.object(engine, "extract_palette", side_effect=engine.WallpaperError("decoder unavailable")):
            with patch.object(engine, "_publish_palette_consumers") as publish:
                result = engine._apply_one(image, preferences, self.home, now=1000, runner=runner)

        self.assertEqual(result["current"], str(image))
        self.assertEqual(engine.load_preferences(self.home)["current"], str(image))
        self.assertIn("accent update incomplete", result["last_error"])
        self.assertFalse(engine.palette_path(self.home).exists())
        publish.assert_not_called()
        self.assertEqual([call[-1] for call in calls if call[0] == "awww"], [str(image)])


    def test_palette_consumers_are_isolated_and_all_are_attempted(self):
        calls = []
        palette = engine.palette_from_pixels([(30, 80, 220)] * 10)

        def waybar(*args, **kwargs):
            calls.append("Waybar")
            raise RuntimeError("simulated Waybar failure")

        def appearance(*args, **kwargs):
            calls.append("appearance")
            return {"hyprland_update_error": "simulated live border failure"}

        def icons(*args, **kwargs):
            calls.append("icons")
            raise RuntimeError("simulated icon cache failure")

        def cursor(*args, **kwargs):
            calls.append("cursor")

        def sddm(*args, **kwargs):
            calls.append("sddm")
            raise RuntimeError("simulated SDDM accent snapshot failure")

        with patch.object(engine.waybar_settings, "apply_wallpaper_palette", side_effect=waybar):
            with patch.object(engine.appearance, "apply_wallpaper_palette", side_effect=appearance):
                with patch.object(engine.brand_palette, "apply_wallpaper_palette", side_effect=icons):
                    with patch.object(engine.brand_cursor, "apply_wallpaper_palette", side_effect=cursor):
                        with patch.object(engine, "_sync_sddm_accent_palette", side_effect=sddm):
                            failures = engine._publish_palette_consumers(palette, self.home)

        self.assertEqual(calls, ["icons", "cursor", "appearance", "Waybar", "sddm"])
        self.assertEqual(len(failures), 4)
        self.assertIn("Arcana icons", failures[0])
        self.assertIn("simulated live border failure", failures[1])
        self.assertIn("Waybar", failures[2])
        self.assertIn("simulated SDDM accent snapshot failure", failures[3])

    def test_wallpaper_palette_update_also_refreshes_the_greeter_background_snapshot(self):
        image = self.folder / "current.png"
        image.write_bytes(b"valid source image data")
        palette = {"schema": 1, "accent": "#2864c7", "fallback_used": False}
        with patch.object(engine, "_sync_sddm_background", return_value=True) as background:
            with patch.object(engine, "extract_palette", return_value=palette):
                with patch.object(engine, "_publish_palette_consumers", return_value=[]) as consumers:
                    failures = engine._update_wallpaper_palette(image, self.home)
        self.assertEqual(failures, [])
        background.assert_called_once_with(image)
        consumers.assert_called_once_with(palette, self.home)

    def test_sddm_background_snapshot_normalizes_to_png_and_is_atomic(self):
        import binascii
        import struct
        import zlib
        import stat
        from types import SimpleNamespace

        def chunk(kind, payload):
            return (
                struct.pack(">I", len(payload))
                + kind + payload
                + struct.pack(">I", binascii.crc32(kind + payload) & 0xffffffff)
            )

        png_signature = bytes.fromhex("89504e470d0a1a0a")
        scanline = bytes((0x00, 0x80, 0x20, 0x40))
        png = (
            png_signature
            + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(scanline))
            + chunk(b"IEND", b"")
        )

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            image = root / "wallpaper.png"
            image.write_bytes(png)
            snapshot = root / "sddm"
            snapshot.mkdir()
            real_lstat = Path.lstat

            def root_owned_snapshot(path):
                if path == snapshot:
                    return SimpleNamespace(st_mode=stat.S_IFDIR | 0o775, st_uid=0, st_gid=0)
                return real_lstat(path)

            with patch.object(engine, "SDDM_SNAPSHOT_DIR", snapshot):
                with patch.object(Path, "lstat", root_owned_snapshot):
                    self.assertTrue(engine._sync_sddm_background(image))

            target = snapshot / "background.png"
            self.assertEqual(target.read_bytes()[:8], png_signature)

            # A world-writable snapshot is still unsafe and must be rejected.
            def world_writable_snapshot(path):
                if path == snapshot:
                    return SimpleNamespace(st_mode=stat.S_IFDIR | 0o777, st_uid=0, st_gid=0)
                return real_lstat(path)

            with patch.object(engine, "SDDM_SNAPSHOT_DIR", snapshot):
                with patch.object(Path, "lstat", world_writable_snapshot):
                    self.assertFalse(engine._sync_sddm_background(image))
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o644)
            self.assertGreater(target.stat().st_size, 32)

    def test_sddm_accent_snapshot_uses_only_validated_wallpaper_colors(self):
        import json
        import stat
        from types import SimpleNamespace

        with tempfile.TemporaryDirectory() as temporary:
            snapshot = Path(temporary) / "sddm"
            snapshot.mkdir()
            real_lstat = Path.lstat

            def root_owned_directory(path):
                if path == snapshot:
                    return SimpleNamespace(st_mode=stat.S_IFDIR | 0o755, st_uid=0)
                return real_lstat(path)

            palette = {
                "schema": 1,
                "accent": "#2864C7",
                "accent_foreground": "#ffffff",
                "secondary": "#7556b5",
                "fallback_used": False,
            }
            with patch.object(engine, "SDDM_SNAPSHOT_DIR", snapshot):
                with patch.object(Path, "lstat", root_owned_directory):
                    self.assertTrue(engine._sync_sddm_accent_palette(palette))

            target = snapshot / "accent.json"
            saved = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(saved, {
                "schema": 1,
                "accent": "#2864c7",
                "accent_foreground": "#ffffff",
            })
            self.assertEqual(target.stat().st_mode & 0o777, 0o644)

    def test_sddm_accent_snapshot_rejects_invalid_color_and_symlink_targets(self):
        import stat
        from types import SimpleNamespace

        with tempfile.TemporaryDirectory() as temporary:
            snapshot = Path(temporary) / "sddm"
            snapshot.mkdir()
            target = snapshot / "accent.json"
            protected = Path(temporary) / "protected.json"
            protected.write_text('{"schema":1,"accent":"#123456"}\n', encoding="utf-8")
            target.symlink_to(protected)
            real_lstat = Path.lstat

            def root_owned_directory(path):
                if path == snapshot:
                    return SimpleNamespace(st_mode=stat.S_IFDIR | 0o755, st_uid=0)
                return real_lstat(path)

            with patch.object(engine, "SDDM_SNAPSHOT_DIR", snapshot):
                with patch.object(Path, "lstat", root_owned_directory):
                    self.assertFalse(engine._sync_sddm_accent_palette({
                        "schema": 1,
                        "accent": "red",
                        "accent_foreground": "#ffffff",
                    }))
                    self.assertFalse(engine._sync_sddm_accent_palette({
                        "schema": 1,
                        "accent": "#b51e3a",
                        "accent_foreground": "#ffffff",
                    }))
            self.assertEqual(
                protected.read_text(encoding="utf-8"),
                '{"schema":1,"accent":"#123456"}\n',
            )

    def test_single_image_rotation_advances_schedule_without_replaying_wallpaper(self):
        image = self.folder / "only.png"
        image.write_bytes(b"one image")
        preferences = dict(
            engine.defaults(), folder=str(self.folder), current=str(image),
            active=True, interval_seconds=900, next_change=900,
        )
        engine.save_preferences(preferences, self.home)
        palette = engine.palette_from_pixels([(30, 80, 220)] * 10, "dark", str(image))
        calls = []

        def runner(argv):
            calls.append(argv)

        with patch.object(engine, "extract_palette", return_value=palette):
            with patch.object(engine, "_publish_palette_consumers", return_value=[]):
                changed = engine.tick(self.home, now=900, runner=runner)

        self.assertTrue(changed)
        saved = engine.load_preferences(self.home)
        self.assertEqual(saved["current"], str(image))
        self.assertEqual(saved["next_change"], 1800)
        self.assertFalse(any(call and call[0] == "awww" for call in calls))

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

    def test_tick_retries_pending_accent_consumers_before_rotation_is_due(self):
        image = self.folder / "current.png"
        image.write_bytes(b"committed wallpaper")
        original = dict(
            engine.defaults(),
            folder=str(self.folder),
            active=True,
            current=str(image),
            next_change=1800,
            history=[str(self.folder / "previous.png")],
            last_error="Wallpaper accent update incomplete: Waybar: temporary reload failure",
        )
        engine.save_preferences(original, self.home)

        with patch.object(engine, "_update_wallpaper_palette", return_value=[]) as retry:
            with patch.object(engine, "_rotate_locked") as rotate:
                changed = engine.tick(self.home, now=900)

        self.assertFalse(changed)
        retry.assert_called_once_with(image.resolve(), self.home)
        rotate.assert_not_called()
        saved = engine.load_preferences(self.home)
        self.assertEqual(saved["current"], str(image))
        self.assertEqual(saved["next_change"], 1800)
        self.assertEqual(saved["history"], original["history"])
        self.assertEqual(saved["last_error"], "")

    def test_tick_keeps_failed_accent_retry_visible_without_advancing_schedule(self):
        image = self.folder / "current.png"
        image.write_bytes(b"committed wallpaper")
        original = dict(
            engine.defaults(),
            folder=str(self.folder),
            active=True,
            current=str(image),
            next_change=1800,
            last_error="Wallpaper accent update incomplete: cursor manager unavailable",
        )
        engine.save_preferences(original, self.home)

        with patch.object(
            engine, "_update_wallpaper_palette",
            return_value=["Waybar: temporary reload failure", "cursor: socket unavailable"],
        ) as retry:
            with patch.object(engine, "_rotate_locked") as rotate:
                changed = engine.tick(self.home, now=900)

        self.assertFalse(changed)
        retry.assert_called_once_with(image.resolve(), self.home)
        rotate.assert_not_called()
        saved = engine.load_preferences(self.home)
        self.assertEqual(saved["current"], str(image))
        self.assertEqual(saved["next_change"], 1800)
        self.assertIn("Waybar: temporary reload failure", saved["last_error"])
        self.assertIn("cursor: socket unavailable", saved["last_error"])

    def test_paused_or_not_due_timer_is_noop(self):
        prefs=dict(engine.defaults(),folder=str(self.folder),active=False,next_change=100)
        engine.save_preferences(prefs,self.home); self.assertFalse(engine.tick(self.home,now=200))
        prefs["active"]=True; prefs["next_change"]=300; engine.save_preferences(prefs,self.home)
        self.assertFalse(engine.tick(self.home,now=200))

if __name__=="__main__": unittest.main()
