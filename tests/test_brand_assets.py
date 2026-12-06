from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "scripts/install/deploy-brand-assets.py"

spec = importlib.util.spec_from_file_location("ouroboros_brand_deployer", DEPLOY)
brand = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(brand)


class BrandThemeTests(unittest.TestCase):
    def test_source_inventory_is_static_complete_and_matches_installer(self):
        self.assertEqual(len(brand.SOURCE_FILES), len(set(brand.SOURCE_FILES)))
        self.assertIn("brand/crest.svg", brand.SOURCE_FILES)
        self.assertIn("brand/icons/index.theme", brand.SOURCE_FILES)
        self.assertIn("brand/cursors/manifest.hl", brand.SOURCE_FILES)
        for relative in brand.SOURCE_FILES:
            with self.subTest(relative=relative):
                self.assertTrue((ROOT / relative).is_file(), relative)
                self.assertFalse((ROOT / relative).is_symlink(), relative)
        installer = (ROOT / "install.sh").read_text(encoding="utf-8")
        for relative in brand.SOURCE_FILES:
            self.assertIn(relative, installer)

    def test_single_icon_theme_has_distinct_application_glyphs(self):
        index = (ROOT / "brand/icons/index.theme").read_text(encoding="utf-8")
        self.assertIn("Name=Ouroboros Arcana", index)
        self.assertIn("Inherits=hicolor", index)
        self.assertIn("Directories=scalable/apps;scalable/mimetypes;scalable/places;scalable/devices;scalable/status;scalable/actions;scalable/categories;scalable/emblems;", index)
        self.assertIn("Directories=scalable/apps", index)
        required = {
            "firefox.svg", "steam.svg", "discord.svg", "spotify.svg",
            "org.archhyprland.Settings.svg", "org.archhyprland.Wallpaper.svg",
            "org.archhyprland.ControlCenter.svg", "org.ouroboros.ImageViewer.svg",
        }
        available = {Path(item).name for item in brand.ICON_FILES}
        self.assertTrue(required.issubset(available))
        for name in required:
            content = (ROOT / "brand/icons/scalable/apps" / name).read_text(encoding="utf-8")
            self.assertIn("<svg", content)
            self.assertIn('viewBox="0 0 360 360"', content)

    def test_one_fixed_broadsword_pointer_is_recolorable(self):
        import xml.etree.ElementTree as ET

        self.assertEqual(
            brand.brand_cursor.POINTER_STYLE_OPTIONS,
            {"broadsword": "Royal broadsword"},
        )
        self.assertEqual(
            brand.brand_cursor.POINTER_STYLE_SOURCES,
            {"broadsword": "pointer_broadsword"},
        )
        source = (ROOT / "brand/cursors/source/pointer_broadsword.svg").read_bytes()
        root = ET.fromstring(source)
        self.assertEqual(
            root.find("{http://www.w3.org/2000/svg}title").text,
            "Ouroboros Royal Broadsword Pointer",
        )
        recolored = brand.brand_palette.recolor_svg(
            source,
            {"schema": 1, "accent": "#2864c7", "fallback_used": False},
        )
        self.assertNotIn(b"#b51e3a", recolored)
        self.assertNotIn(b"#70172a", recolored)
        self.assertIn(b"#0a0b0e", recolored)

    def test_selected_pointer_style_builds_both_cursor_formats_from_selected_source(self):
        import xml.etree.ElementTree as ET

        calls = []
        with tempfile.TemporaryDirectory() as temporary:
            stage = Path(temporary) / "Ouroboros-Cursor"
            stage.mkdir()
            brand._build_cursor_theme(
                ROOT, stage, pointer_style="broadsword",
                runner=self.fake_runner(calls),
            )
            active = ET.fromstring(
                (stage / "hyprcursors/left_ptr/image.svg").read_bytes()
            )
            self.assertEqual(
                active.find("{http://www.w3.org/2000/svg}title").text,
                "Ouroboros Royal Broadsword Pointer",
            )
            meta = (stage / "hyprcursors/left_ptr/meta.hl").read_text(encoding="utf-8")
            self.assertIn("hotspot_x = 0.0625", meta)
            self.assertIn("hotspot_y = 0.0625", meta)
            self.assertTrue((stage / "cursors/left_ptr").is_file())
            self.assertTrue((stage / "templates/source/pointer_quill.svg").is_file())

    def test_pointer_style_preference_rebuilds_both_themes_and_survives_palette_updates(self):
        import json
        import xml.etree.ElementTree as ET

        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            config = home / ".config"
            data_home = home / ".local/share"
            roots = (
                data_home / "icons" / brand.CURSOR_THEME,
                home / ".icons" / brand.CURSOR_THEME,
            )
            calls = []
            for root in roots:
                root.mkdir(parents=True)
                brand._build_cursor_theme(ROOT, root, runner=self.fake_runner(calls))

            environment = {
                "HOME": str(home),
                "XDG_CONFIG_HOME": str(config),
                "XDG_DATA_HOME": str(data_home),
            }
            with patch.dict(os.environ, environment, clear=False):
                with patch.object(
                    brand.brand_cursor, "_has_live_cursor_manager", return_value=False
                ):
                    selected = brand.brand_cursor.set_pointer_style(
                        "broadsword", home=home, runner=self.fake_runner(calls)
                    )
                self.assertEqual(selected, "broadsword")
                self.assertEqual(brand.brand_cursor.load_pointer_style(home), "broadsword")
                saved = json.loads(
                    (config / "ouroboros/cursor-style.json").read_text(encoding="utf-8")
                )
                self.assertEqual(saved, {"schema": 1, "pointer_style": "broadsword"})
                for root in roots:
                    active = ET.fromstring(
                        (root / "hyprcursors/left_ptr/image.svg").read_bytes()
                    )
                    self.assertEqual(
                        active.find("{http://www.w3.org/2000/svg}title").text,
                        "Ouroboros Royal Broadsword Pointer",
                    )
                    self.assertTrue((root / "cursors/left_ptr").is_file())

            with patch.dict(os.environ, environment, clear=False):
                self.assertEqual(brand.brand_cursor.load_pointer_style(home), "broadsword")
                calls.clear()
                with patch.object(
                    brand.brand_cursor, "_has_live_cursor_manager", return_value=False
                ):
                    brand.brand_cursor.apply_wallpaper_palette(
                        {"schema": 1, "accent": "#2864c7", "fallback_used": False},
                        home=home,
                        runner=self.fake_runner(calls),
                    )
                for root in roots:
                    active = ET.fromstring(
                        (root / "hyprcursors/left_ptr/image.svg").read_bytes()
                    )
                    self.assertEqual(
                        active.find("{http://www.w3.org/2000/svg}title").text,
                        "Ouroboros Royal Broadsword Pointer",
                    )

    def test_legacy_cursor_preferences_migrate_to_the_single_broadsword_pointer(self):
        import json

        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            config = home / ".config" / "ouroboros"
            config.mkdir(parents=True)
            state = config / "cursor-style.json"
            state.write_text(
                json.dumps({"schema": 1, "pointer_style": "grimoire"}),
                encoding="utf-8",
            )
            with patch.dict(os.environ, {"XDG_CONFIG_HOME": str(home / ".config")}):
                self.assertEqual(brand.brand_cursor.load_pointer_style(home), "broadsword")
            self.assertEqual(
                json.loads(state.read_text(encoding="utf-8")),
                {"schema": 1, "pointer_style": "broadsword"},
            )
            with self.assertRaises(brand.brand_cursor.CursorPaletteError):
                brand.brand_cursor.set_pointer_style("quill", home=home)

    def test_live_hyprland_resolver_recovers_when_systemd_keeps_a_stale_signature(self):
        import socket

        with tempfile.TemporaryDirectory() as temporary:
            runtime = Path(temporary) / "runtime"
            instance = runtime / "hypr" / "live-session"
            instance.mkdir(parents=True)
            socket_path = instance / ".socket.sock"
            listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                listener.bind(str(socket_path))
                listener.listen(1)
                with patch.dict(os.environ, {
                    "XDG_RUNTIME_DIR": str(runtime),
                    "HYPRLAND_INSTANCE_SIGNATURE": "stale-session",
                }):
                    self.assertEqual(
                        brand.brand_cursor._active_hyprland_signature(),
                        "live-session",
                    )
            finally:
                listener.close()

    def test_sddm_greeter_reads_the_canonical_wallpaper_snapshot(self):
        source = (ROOT / "config/sddm/ouroboros-glass/Main.qml").read_text(encoding="utf-8")
        self.assertIn(
            'source: "file:///var/lib/sddm/ouroboros/background.png"',
            source,
        )
        self.assertIn(
            'source: "file:///var/lib/sddm/ouroboros/crest.svg"',
            source,
        )
        self.assertNotIn("source: config.background", source)

    def test_every_waybar_icon_asset_belongs_to_the_arcana_status_context(self):
        required = {
            *brand.brand_icons.ICON_ARTWORK["status"].keys(),
        }
        expected_waybar = {
            "ouroboros-waybar-launcher.svg",
            "ouroboros-waybar-power.svg",
            "ouroboros-waybar-workspace-active.svg",
            "ouroboros-waybar-workspace-idle.svg",
            "ouroboros-waybar-window.svg",
            "ouroboros-waybar-media.svg",
            "ouroboros-waybar-cpu.svg",
            "ouroboros-waybar-memory.svg",
            "ouroboros-waybar-temperature.svg",
            "ouroboros-waybar-disk.svg",
            "ouroboros-waybar-network.svg",
            "ouroboros-waybar-bluetooth.svg",
            "ouroboros-waybar-audio.svg",
            "ouroboros-waybar-notifications.svg",
            "ouroboros-waybar-language.svg",
            "ouroboros-waybar-idle.svg",
            "ouroboros-waybar-updates.svg",
        }
        self.assertTrue(expected_waybar.issubset(required))
        rendered = {
            filename for _context, filename, _title, _symbol
            in brand.brand_icons.iter_assets()
        }
        self.assertTrue(expected_waybar.issubset(rendered))

    def test_live_palette_update_refreshes_hyprcursor_even_when_signature_is_unchanged(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            data_home = home / ".local/share"
            theme = data_home / "icons" / brand.CURSOR_THEME
            theme.mkdir(parents=True)
            calls = []
            brand._build_cursor_theme(ROOT, theme, runner=self.fake_runner(calls))
            # The XCursor/Hyprcursor assets already match this wallpaper hue.
            palette = {"schema": 1, "accent": "#2864c7", "fallback_used": False}
            with patch.dict(os.environ, {
                "HOME": str(home),
                "XDG_DATA_HOME": str(data_home),
                "XDG_CONFIG_HOME": str(home / ".config"),
            }):
                with patch.object(brand.brand_cursor, "_has_live_cursor_manager", return_value=True):
                    with patch.object(brand.brand_cursor, "_refresh_cursor_manager", return_value=True) as refresh:
                        brand.brand_cursor.apply_wallpaper_palette(
                            palette, home=home, runner=self.fake_runner(calls)
                        )
            refresh.assert_called_once()

    def test_pointer_style_idle_and_click_roles_share_identical_rendered_artwork(self):
        for style, source in brand.brand_cursor.POINTER_STYLE_SOURCES.items():
            with self.subTest(style=style), tempfile.TemporaryDirectory() as temporary:
                stage = Path(temporary) / style
                stage.mkdir()
                brand._build_cursor_theme(
                    ROOT, stage, pointer_style=style, runner=self.fake_runner([])
                )
                self.assertEqual(
                    (stage / "cursors/left_ptr").read_bytes(),
                    (stage / "cursors/hand2").read_bytes(),
                )
                self.assertEqual(
                    (stage / "hyprcursors/left_ptr/image.svg").read_bytes(),
                    (stage / "hyprcursors/hand/image.svg").read_bytes(),
                )
                expected = (ROOT / "brand/cursors/source" / f"{source}.svg").read_bytes()
                self.assertEqual(
                    (stage / "hyprcursors/left_ptr/image.svg").read_bytes(),
                    brand.brand_palette.recolor_svg(
                        expected,
                        {"schema": 1, "accent": "#b52c20", "fallback_used": False},
                    ),
                )

    def test_sddm_cursor_snapshot_copies_only_the_xcursor_payload(self):
        import stat
        from types import SimpleNamespace

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = root / "home"
            home.mkdir()
            theme = home / ".local/share/icons/Ouroboros-Cursor"
            (theme / "cursors").mkdir(parents=True)
            (theme / "index.theme").write_text("[Icon Theme]\nName=Ouroboros Cursor\n", encoding="utf-8")
            (theme / "cursors/left_ptr").write_bytes(b"xcursor")
            snapshot = root / "sddm"
            snapshot.mkdir()
            real_lstat = Path.lstat
            def fake_lstat(path):
                if path == snapshot:
                    return SimpleNamespace(st_mode=stat.S_IFDIR | 0o755, st_uid=0)
                return real_lstat(path)
            with patch.object(brand.brand_cursor, "SDDM_SNAPSHOT_DIR", snapshot), patch.object(Path, "lstat", fake_lstat):
                self.assertTrue(brand.brand_cursor.sync_sddm_xcursor(theme))
            mirrored = snapshot / "icons/Ouroboros-Cursor"
            self.assertEqual((mirrored / "cursors/left_ptr").read_bytes(), b"xcursor")
            self.assertEqual((mirrored / "index.theme").read_text(encoding="utf-8"), "[Icon Theme]\nName=Ouroboros Cursor\n")
            self.assertEqual(stat.S_IMODE(mirrored.stat().st_mode), 0o755)

    def test_cursor_theme_has_both_native_hyprcursor_and_legacy_xcursor_sources(self):
        manifest = (ROOT / "brand/cursors/manifest.hl").read_text(encoding="utf-8")
        self.assertIn('cursors_directory = "hyprcursors"', manifest)
        index = (ROOT / "brand/cursors/index.theme").read_text(encoding="utf-8")
        self.assertIn("Name=Ouroboros Cursor", index)
        self.assertTrue({"left_ptr", "hand2", "text", "wait", "crosshair", "move",
                         "grab", "grabbing", "ew-resize", "ns-resize",
                         "nwse-resize", "nesw-resize", "not-allowed"}.issubset(brand.XCURSOR_MAP))
        self.assertEqual(len(brand.HYPRCURSOR_MAP), 14)
        for name in brand.CURSOR_SOURCES:
            path = ROOT / f"brand/cursors/source/{name}.svg"
            self.assertIn('viewBox="0 0 64 64"', path.read_text(encoding="utf-8"))

    def test_cursor_pointer_uses_the_recolorable_regal_dragon_talon_design(self):
        import xml.etree.ElementTree as ET

        pointer = (ROOT / "brand/cursors/source/pointer.svg").read_text(encoding="utf-8")
        manifest = (ROOT / "brand/cursors/manifest.hl").read_text(encoding="utf-8")
        root = ET.fromstring(pointer)
        self.assertEqual(root.find("{http://www.w3.org/2000/svg}title").text, "Regal Dragon Talon Pointer")
        self.assertIn("#0a0b0e", pointer)
        self.assertIn("#b51e3a", pointer)
        self.assertIn("wallpaper-recolored", root.find("{http://www.w3.org/2000/svg}desc").text)
        self.assertIn("wallpaper-recolored", manifest.casefold())


    def test_cursor_artwork_uses_a_regal_medieval_symbol_for_each_pointer_role(self):
        import xml.etree.ElementTree as ET

        expected = {
            "pointer.svg": "Regal Dragon Talon Pointer",
            "selection_sword.svg": "Crowned Crimson Scepter Cursor",
            "busy.svg": "Crowned Crimson Scepter Cursor",
            "text.svg": "Scribe's Quill Text Cursor",
            "crosshair.svg": "Celestial Grimoire Compass Cursor",
            "move.svg": "Twin Broadsword Compass Cursor",
            "grab.svg": "Open Royal Gauntlet Cursor",
            "grabbed.svg": "Closed Royal Gauntlet Cursor",
            "resize_ew.svg": "Silver Broadsword Horizontal Resize",
            "resize_ns.svg": "Silver Broadsword Vertical Resize",
            "resize_diag.svg": "Ornate Sword Diagonal Resize",
            "resize_anti.svg": "Ornate Reverse Sword Diagonal Resize",
            "forbidden.svg": "Heraldic Sword Prohibition Sigil",
        }
        for filename, title in expected.items():
            with self.subTest(filename=filename):
                path = ROOT / "brand/cursors/source" / filename
                root = ET.fromstring(path.read_text(encoding="utf-8"))
                self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
                self.assertEqual(root.attrib["viewBox"], "0 0 64 64")
                self.assertEqual(root.find("{http://www.w3.org/2000/svg}title").text, title)


    def test_pointer_and_cursor_family_publish_the_current_wallpaper_hue(self):
        palette = {"schema": 1, "accent": "#2864c7", "fallback_used": False}
        for name in brand.CURSOR_SOURCES:
            source = (ROOT / "brand/cursors/source" / f"{name}.svg").read_bytes()
            active = brand.brand_palette.recolor_svg(source, palette)
            self.assertNotEqual(active, source, name)
            self.assertIn(b"#0a0b0e", active, name)
            self.assertNotIn(b"#b51e3a", active, name)
            self.assertNotIn(b"#70172a", active, name)

    def test_arcana_icons_use_obisidian_medallions_without_crests_or_weapons(self):
        import xml.etree.ElementTree as ET

        samples = (
            brand.brand_icons.render_svg("Firefox", "web"),
            brand.brand_icons.render_svg("Documents", "folder"),
            brand.brand_icons.render_svg("Ornament", "ornament"),
            brand.brand_icons.render_svg("Emblem", "emblem"),
            brand.brand_icons.render_application_fallback("Unlisted application", "unlisted-app"),
        )
        for rendered in samples:
            with self.subTest(svg=rendered[:100]):
                root = ET.fromstring(rendered)
                self.assertEqual(root.attrib.get("data-theme"), "arcana-medallion")
                self.assertEqual(root.attrib.get("data-primary-motif"), "ornate-rings")
                self.assertIsNotNone(root.find("{http://www.w3.org/2000/svg}desc"))
                self.assertIsNotNone(root.find(".//*[@data-role='semantic-glyph']"))
                self.assertNotIn(b"shield", rendered.lower())
                self.assertNotIn(b"sword", rendered.lower())
                self.assertNotIn(b"crossed", rendered.lower())

    def test_curated_application_marks_are_preserved_inside_arcana_medallions(self):
        import xml.etree.ElementTree as ET

        source = (ROOT / "brand/icons/scalable/apps/firefox.svg").read_bytes()
        decorated = brand.brand_icons.decorate_existing_svg("Firefox Browser", source)
        root = ET.fromstring(decorated)
        self.assertEqual(root.attrib["data-theme"], "arcana-medallion")
        self.assertEqual(root.attrib["data-primary-motif"], "ornate-rings")
        self.assertFalse(root.findall(".//*[@data-weapon]"))
        rendered = decorated.decode("utf-8")
        self.assertIn("M111 159q-15-35", rendered)
        self.assertNotIn("M180 14 215 30", rendered)
        self.assertIn('viewBox="40 30 280 300"', rendered)

    def test_all_cursor_sources_are_recolorable_and_idle_selection_share_artwork(self):
        for name in brand.CURSOR_SOURCES:
            content = (ROOT / f"brand/cursors/source/{name}.svg").read_text(encoding="utf-8")
            with self.subTest(name=name):
                self.assertIn("#0a0b0e", content)
                self.assertIn("#b51e3a", content)
                self.assertNotIn("#e2e5ec", content)
                self.assertNotIn("#c6cbd5", content)
                recolored = brand.brand_palette.recolor_svg(
                    content.encode("utf-8"),
                    {"schema": 1, "accent": "#2864c7", "fallback_used": False},
                ).decode("utf-8")
                self.assertNotIn("#b51e3a", recolored.casefold())
                self.assertNotIn("#70172a", recolored.casefold())
                self.assertIn("#0a0b0e", recolored.casefold())
        self.assertEqual(brand.XCURSOR_MAP["hand2"], ("pointer", 5, 3))
        self.assertEqual(brand.XCURSOR_MAP["wait"][0], "busy")
        self.assertEqual(
            (ROOT / "brand/cursors/source/selection_sword.svg").read_bytes(),
            (ROOT / "brand/cursors/source/busy.svg").read_bytes(),
            "Idle and selection cursor artwork must be byte-for-byte identical.",
        )
        self.assertEqual(brand.HYPRCURSOR_MAP["hand"][0], "pointer")
        self.assertEqual(brand.HYPRCURSOR_MAP["wait"][0], "busy")
        self.assertEqual(brand.XCURSOR_MAP["left_ptr"], ("pointer", 5, 3))
        self.assertEqual(brand.XCURSOR_MAP["openhand"], ("grab", 32, 7))
        self.assertEqual(brand.XCURSOR_MAP["closedhand"], ("grabbed", 32, 8))
        self.assertEqual(brand.HYPRCURSOR_MAP["grab"], ("grab", ("grab", "openhand"), (0.5000, 0.1094)))
        self.assertEqual(brand.HYPRCURSOR_MAP["grabbing"], ("grabbed", ("grabbing", "closedhand"), (0.5000, 0.1250)))
        self.assertEqual(brand.HYPRCURSOR_MAP["hand"][0], "pointer")
        self.assertEqual(brand.HYPRCURSOR_MAP["hand"][2], (0.0781, 0.0469))
        self.assertFalse((ROOT / "brand/cursors/source/hand.svg").exists())


    def test_arcana_covers_common_freedesktop_icon_contexts_and_missing_apps(self):
        index = (ROOT / "brand/icons/index.theme").read_text(encoding="utf-8")
        for context in ("apps", "mimetypes", "places", "devices", "status",
                        "actions", "categories", "emblems"):
            with self.subTest(context=context):
                self.assertIn(f"scalable/{context}", index)
                self.assertTrue(brand.brand_icons.ICON_ARTWORK[context])
        required_apps = {
            "cockos-reaper.svg", "gx_head.svg", "map-globe.svg",
            "libreoffice-calc.svg", "libreoffice-writer.svg",
            "libreoffice-draw.svg", "libreoffice-impress.svg",
            "libreoffice-base.svg", "libreoffice-math.svg",
            "libreoffice-startcenter.svg", "hwloc.svg", "pinentry.svg",
            "preferences-desktop-theme.svg", "qv4l2.svg", "qvidcap.svg",
            "xarchiver.svg", "applications-system-symbolic.svg",
            "org.xfce.about.svg", "steam_icon_601150.svg", "steam_icon_220440.svg",
        }
        self.assertTrue(required_apps.issubset(brand.brand_icons.ICON_ARTWORK["apps"]))
        import xml.etree.ElementTree as ET
        for context, filename, title, symbol in brand.brand_icons.iter_assets():
            with self.subTest(context=context, filename=filename):
                rendered = brand.brand_icons.render_svg(title, symbol)
                root = ET.fromstring(rendered)
                self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
                self.assertIsNotNone(root.find("{http://www.w3.org/2000/svg}title"))
                self.assertEqual(root.attrib.get("data-theme"), "arcana-medallion")
                self.assertEqual(root.attrib.get("data-primary-motif"), "ornate-rings")
                self.assertFalse(root.findall(".//*[@data-weapon]"))


    def test_installed_app_icon_inventory_adds_arcana_sigils_for_unknown_apps(self):
        with tempfile.TemporaryDirectory() as temporary:
            applications = Path(temporary) / "applications"
            applications.mkdir()
            (applications / "sample.desktop").write_text(
                "[Desktop Entry]\nName=Sample App\nIcon=sample-arcana-app\n",
                encoding="utf-8",
            )
            (applications / "known.desktop").write_text(
                "[Desktop Entry]\nName=Firefox\nIcon=firefox\n",
                encoding="utf-8",
            )
            (applications / "absolute.desktop").write_text(
                "[Desktop Entry]\nName=Absolute Icon\nIcon=/usr/share/pixmaps/custom.png\n",
                encoding="utf-8",
            )
            discovered = list(brand.brand_icons.iter_installed_application_icons((applications,)))
            self.assertEqual(discovered, [("sample-arcana-app.svg", "sample-arcana-app")])
            import xml.etree.ElementTree as ET
            fallback = brand.brand_icons.render_application_fallback("Sample App", "sample-arcana-app")
            root = ET.fromstring(fallback)
            self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
            self.assertIn(b"SA", fallback)

    def fake_runner(self, calls):
        def runner(argv, **kwargs):
            command = list(argv)
            calls.append(command)
            if command[0] == "rsvg-convert":
                output = next(item.split("=", 1)[1] for item in command if item.startswith("--output="))
                Path(output).write_bytes(b"synthetic-png")
            elif command[0] == "xcursorgen":
                Path(command[-1]).write_bytes(b"synthetic-xcursor")
            elif Path(command[0]).name == "flatpak":
                pass
            else:
                raise AssertionError(command)
            return subprocess.CompletedProcess(command, 0, stdout="", stderr="")
        return runner

    def test_cursor_build_outputs_hyprcursor_metadata_and_xcursor_binaries(self):
        calls = []
        with tempfile.TemporaryDirectory() as temporary:
            stage = Path(temporary) / "Ouroboros-Cursor"
            stage.mkdir()
            brand._build_cursor_theme(ROOT, stage, runner=self.fake_runner(calls))
            render_sizes = {
                part for command in calls if command[0] == "rsvg-convert"
                for part in command if part.startswith("--width=")
            }
            self.assertEqual(render_sizes, {"--width=30", "--width=60"})
            self.assertTrue((stage / "manifest.hl").is_file())
            self.assertTrue((stage / "index.theme").is_file())
            self.assertTrue((stage / "cursors/left_ptr").is_file())
            self.assertTrue((stage / "cursors/hand2").is_file())
            self.assertTrue((stage / "cursors/not-allowed").is_file())
            self.assertTrue((stage / "hyprcursors/left_ptr/image.svg").is_file())
            self.assertTrue((stage / "templates/source/pointer.svg").is_file())
            meta = (stage / "hyprcursors/left_ptr/meta.hl").read_text(encoding="utf-8")
            self.assertIn("hotspot_x = 0.0625", meta)
            self.assertIn("define_override = default", meta)
            self.assertIn("define_size = 64, image.svg", meta)
            unique_xcursor_shapes = {
                (source, hot_x, hot_y)
                for source, hot_x, hot_y in brand.XCURSOR_MAP.values()
            }
            self.assertEqual(sum(c[0] == "xcursorgen" for c in calls), len(unique_xcursor_shapes))

    def test_deploy_installs_themes_configures_toolkits_and_limits_flatpak_access(self):
        import xml.etree.ElementTree as ET

        calls = []
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            icons = home / ".local/share/icons"
            old_icon = icons / brand.ICON_THEME
            old_cursor = icons / brand.CURSOR_THEME
            old_icon.mkdir(parents=True)
            old_cursor.mkdir(parents=True)
            (old_icon / "old.txt").write_text("preserve as backup", encoding="utf-8")
            (old_cursor / "old.txt").write_text("preserve as backup", encoding="utf-8")
            config = home / ".config"
            gtk_theme = home / ".themes" / brand.GTK_THEME
            (gtk_theme / "gtk-4.0").mkdir(parents=True)
            (config / "gtk-3.0").mkdir(parents=True)
            (config / "gtk-3.0/settings.ini").write_text(
                "[Settings]\ngtk-theme-name=Adwaita\ngtk-cursor-theme-name=OldCursor\n",
                encoding="utf-8",
            )
            (config / "qt6ct").mkdir()
            (config / "qt6ct/qt6ct.conf").write_text(
                "[Appearance]\ncustom_palette=true\nicon_theme=OldTheme\n",
                encoding="utf-8",
            )
            environment = {
                "HOME": str(home),
                "XDG_DATA_HOME": str(home / ".local/share"),
                "XDG_CONFIG_HOME": str(config),
            }
            with patch.dict(os.environ, environment, clear=False):
                with patch.object(brand.os, "geteuid", return_value=1000):
                    with patch.object(brand.shutil, "which", side_effect=lambda name, path=None: {
                        "rsvg-convert": "/usr/bin/rsvg-convert",
                        "xcursorgen": "/usr/bin/xcursorgen",
                        "gsettings": None,
                        "flatpak": "/usr/bin/flatpak",
                    }.get(name)):
                        result = brand.deploy(ROOT, home, runner=self.fake_runner(calls))
            self.assertEqual(result["icons"], icons / brand.ICON_THEME)
            self.assertEqual(result["cursor"], icons / brand.CURSOR_THEME)
            self.assertTrue((result["icons"] / "scalable/apps/firefox.svg").is_file())
            self.assertTrue((result["icons"] / "templates/scalable/apps/firefox.svg").is_file())
            firefox_theme = ET.fromstring(
                (result["icons"] / "scalable/apps/firefox.svg").read_bytes()
            )
            self.assertEqual(firefox_theme.attrib["data-theme"], "arcana-medallion")
            self.assertFalse(firefox_theme.findall(".//*[@data-weapon]"))
            for name in brand.ICON_FILES:
                with self.subTest(application_icon=name):
                    icon_root = ET.fromstring(
                        (result["icons"] / "scalable/apps" / name).read_bytes()
                    )
                    self.assertEqual(icon_root.attrib.get("data-theme"), "arcana-medallion")
                    self.assertFalse(icon_root.findall(".//*[@data-weapon]"))
            self.assertTrue((result["icons"] / "scalable/apps/org.archhyprland.Settings.svg").is_file())
            self.assertFalse((result["icons"] / "scalable/apps/ouroboros-crest.svg").exists())
            self.assertTrue((result["icons"] / "scalable/apps/libreoffice-calc.svg").is_file())
            self.assertTrue((result["icons"] / "scalable/apps/cockos-reaper.svg").is_file())
            self.assertTrue((result["icons"] / "scalable/mimetypes/application-pdf.svg").is_file())
            self.assertTrue((result["icons"] / "scalable/places/folder.svg").is_file())
            self.assertTrue((result["icons"] / "scalable/devices/drive-harddisk.svg").is_file())
            self.assertTrue((result["icons"] / "scalable/status/dialog-error.svg").is_file())
            self.assertTrue((result["icons"] / "scalable/actions/edit-copy.svg").is_file())
            self.assertTrue((result["icons"] / "scalable/categories/applications-office.svg").is_file())
            self.assertTrue((result["icons"] / "scalable/emblems/emblem-default.svg").is_file())
            self.assertTrue((result["icons"] / "templates/scalable/mimetypes/application-pdf.svg").is_file())
            self.assertTrue((result["cursor"] / "cursors/left_ptr").is_file())
            self.assertTrue((result["cursor"] / "hyprcursors/hand/meta.hl").is_file())
            self.assertTrue((result["cursor"] / "templates/source/pointer.svg").is_file())
            self.assertTrue((result["cursor"] / "templates/palette-state.json").is_file())
            self.assertTrue((home / ".local/share/ouroboros/templates/crest.svg").is_file())
            self.assertTrue((home / ".icons" / brand.ICON_THEME / "index.theme").is_file())
            self.assertTrue((home / ".icons" / brand.CURSOR_THEME / "cursors/left_ptr").is_file())
            self.assertIn(
                f"Inherits={brand.CURSOR_THEME}",
                (icons / "default/index.theme").read_text(encoding="utf-8"),
            )
            self.assertIn(
                f"Inherits={brand.CURSOR_THEME}",
                (home / ".icons/default/index.theme").read_text(encoding="utf-8"),
            )
            self.assertTrue((home / ".local/share/ouroboros/crest.svg").is_file())

            gtk3 = (config / "gtk-3.0/settings.ini").read_text(encoding="utf-8")
            gtk4 = (config / "gtk-4.0/settings.ini").read_text(encoding="utf-8")
            qt6 = (config / "qt6ct/qt6ct.conf").read_text(encoding="utf-8")
            qt5 = (config / "qt5ct/qt5ct.conf").read_text(encoding="utf-8")
            self.assertIn("gtk-theme-name=Adwaita", gtk3)
            self.assertIn(f"gtk-icon-theme-name={brand.ICON_THEME}", gtk3)
            self.assertIn(f"gtk-cursor-theme-name={brand.CURSOR_THEME}", gtk4)
            self.assertIn("gtk-cursor-theme-size=30", gtk3)
            self.assertIn("gtk-cursor-theme-size=30", gtk4)
            self.assertIn("custom_palette=true", qt6)
            self.assertIn(f"icon_theme={brand.ICON_THEME}", qt6)
            self.assertIn(f"icon_theme={brand.ICON_THEME}", qt5)
            self.assertTrue(list(icons.glob(f"{brand.ICON_THEME}.backup.*")))
            self.assertTrue(list(icons.glob(f"{brand.CURSOR_THEME}.backup.*")))
            flatpak = next(call for call in calls if Path(call[0]).name == "flatpak")
            permissions = [part for part in flatpak if part.startswith("--filesystem=")]
            self.assertEqual(len(permissions), 2)
            self.assertEqual(permissions[0], f"--filesystem={home / '.icons'}:ro")
            self.assertEqual(permissions[1], f"--filesystem={gtk_theme}:ro")
            self.assertTrue(any((config / "gtk-3.0").glob("settings.ini.backup.*")))


    def test_wallpaper_palette_rebuilds_both_cursor_mirrors_from_immutable_sources(self):
        import json

        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            data_home = home / ".local/share"
            roots = (
                data_home / "icons" / brand.CURSOR_THEME,
                home / ".icons" / brand.CURSOR_THEME,
            )
            calls = []
            base_palette = {"schema": 1, "accent": "#b52c20", "fallback_used": False}
            target_palette = {"schema": 1, "accent": "#2864c7", "fallback_used": False}
            for root in roots:
                root.mkdir(parents=True)
                brand._build_cursor_theme(ROOT, root, runner=self.fake_runner(calls))
            original_source = (ROOT / "brand/cursors/source/pointer.svg").read_bytes()

            environment = {
                "HOME": str(home),
                "XDG_DATA_HOME": str(data_home),
            }
            with patch.dict(os.environ, environment, clear=False):
                with patch.object(brand.brand_cursor, "_has_live_cursor_manager", return_value=False):
                    changed = brand.brand_cursor.apply_wallpaper_palette(
                        target_palette, home=home, runner=self.fake_runner(calls)
                    )

            self.assertTrue(changed)
            for root in roots:
                pointer = (root / "hyprcursors/left_ptr/image.svg").read_bytes()
                self.assertNotEqual(pointer, original_source)
                self.assertNotIn(b"#b51e3a", pointer)
                self.assertEqual(
                    (root / "templates/source/pointer.svg").read_bytes(),
                    original_source,
                )
                signature = json.loads((root / "templates/palette-state.json").read_text())
                self.assertEqual(signature["schema"], 2)
                self.assertEqual(signature["artwork"], "accent-tinted-immutable-source")
            # A second pass with the same normalized accent is a true no-op.
            before = len(calls)
            with patch.dict(os.environ, environment, clear=False):
                with patch.object(brand.brand_cursor, "_has_live_cursor_manager", return_value=False):
                    changed_again = brand.brand_cursor.apply_wallpaper_palette(
                        target_palette, home=home, runner=self.fake_runner(calls)
                    )
            self.assertFalse(changed_again)
            self.assertEqual(len(calls), before)


    def test_same_cursor_palette_retries_manager_refresh_after_transient_failure(self):
        import json

        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            data_home = home / ".local/share"
            roots = (
                data_home / "icons" / brand.CURSOR_THEME,
                home / ".icons" / brand.CURSOR_THEME,
            )
            calls = []
            for root in roots:
                root.mkdir(parents=True)
                brand._build_cursor_theme(ROOT, root, runner=self.fake_runner(calls))

            palette = {"schema": 1, "accent": "#b52c20", "fallback_used": False}
            environment = {"HOME": str(home), "XDG_DATA_HOME": str(data_home)}
            with patch.dict(os.environ, environment, clear=False):
                with patch.object(brand.brand_cursor, "_has_live_cursor_manager", return_value=True):
                    with patch.object(
                        brand.brand_cursor, "_refresh_cursor_manager",
                        side_effect=brand.brand_cursor.CursorPaletteError("temporary socket failure"),
                    ):
                        with self.assertRaises(brand.brand_cursor.CursorPaletteError):
                            brand.brand_cursor.apply_wallpaper_palette(palette, home=home)

            for root in roots:
                state = json.loads((root / "templates/palette-state.json").read_text())
                self.assertFalse(state["manager_refreshed"])

            with patch.dict(os.environ, environment, clear=False):
                with patch.object(brand.brand_cursor, "_has_live_cursor_manager", return_value=True):
                    with patch.object(brand.brand_cursor, "_refresh_cursor_manager", return_value=True) as refresh:
                        changed = brand.brand_cursor.apply_wallpaper_palette(palette, home=home)

            self.assertTrue(changed)
            refresh.assert_called_once()
            for root in roots:
                state = json.loads((root / "templates/palette-state.json").read_text())
                self.assertTrue(state["manager_refreshed"])

    def test_failed_flatpak_integration_restores_previous_themes_and_gtk_settings(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            icons = home / ".local/share/icons"
            icons.mkdir(parents=True)
            old_icon = icons / brand.ICON_THEME
            old_cursor = icons / brand.CURSOR_THEME
            old_icon.mkdir()
            old_cursor.mkdir()
            (old_icon / "marker").write_text("old icon", encoding="utf-8")
            (old_cursor / "marker").write_text("old cursor", encoding="utf-8")
            config = home / ".config"
            (config / "gtk-3.0").mkdir(parents=True)
            settings = config / "gtk-3.0/settings.ini"
            settings.write_text("[Settings]\nuser-option=keep\n", encoding="utf-8")
            environment = {
                "HOME": str(home),
                "XDG_DATA_HOME": str(home / ".local/share"),
                "XDG_CONFIG_HOME": str(config),
            }

            def failing_runner(argv, **kwargs):
                command = list(argv)
                if command[0] == "rsvg-convert":
                    output = next(item.split("=", 1)[1] for item in command if item.startswith("--output="))
                    Path(output).write_bytes(b"synthetic-png")
                    return subprocess.CompletedProcess(command, 0, "", "")
                if command[0] == "xcursorgen":
                    Path(command[-1]).write_bytes(b"synthetic-xcursor")
                    return subprocess.CompletedProcess(command, 0, "", "")
                return subprocess.CompletedProcess(command, 1, "", "synthetic flatpak failure")

            with patch.dict(os.environ, environment, clear=False), \
                 patch.object(brand.os, "geteuid", return_value=1000), \
                 patch.object(brand.shutil, "which", side_effect=lambda name, path=None: {
                     "rsvg-convert": "/usr/bin/rsvg-convert",
                     "xcursorgen": "/usr/bin/xcursorgen",
                     "gsettings": None,
                     "flatpak": "/usr/bin/flatpak",
                 }.get(name)):
                with self.assertRaisesRegex(brand.DeploymentError, "flatpak failed"):
                    brand.deploy(ROOT, home, runner=failing_runner)

            self.assertEqual((old_icon / "marker").read_text(encoding="utf-8"), "old icon")
            self.assertEqual((old_cursor / "marker").read_text(encoding="utf-8"), "old cursor")
            self.assertEqual(settings.read_text(encoding="utf-8"), "[Settings]\nuser-option=keep\n")
            self.assertFalse((home / ".icons" / brand.ICON_THEME).exists())
            self.assertFalse((home / ".icons" / brand.CURSOR_THEME).exists())
            self.assertFalse(list(icons.glob(".Ouroboros-*")))


if __name__ == "__main__":
    unittest.main()
