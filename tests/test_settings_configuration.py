from pathlib import Path
import ast
import json
import os
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from settings import app as settings_app, appearance, waybar  # noqa: E402


class SettingsConfigurationTests(unittest.TestCase):
    def test_waybar_preview_has_a_sample_for_every_module(self):
        source = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        assignment = next(
            node for node in ast.walk(tree)
            if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "preview_samples"
                    for target in node.targets)
        )
        samples = {
            ast.literal_eval(key): value
            for key, value in zip(assignment.value.keys, assignment.value.values)
        }
        self.assertEqual(set(samples), set(waybar.MODULE_KEYS))
        self.assertEqual(ast.literal_eval(samples["updates"]), "↑")

    def test_waybar_studio_has_a_label_for_every_module(self):
        source = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        assignment = next(
            node for node in ast.walk(tree)
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Attribute) and target.attr == "waybar_module_labels"
                for target in node.targets
            )
        )
        labels = ast.literal_eval(assignment.value)
        self.assertEqual(set(labels), set(waybar.MODULE_KEYS))
        self.assertEqual(labels["updates"], "Software updates")

    def test_keybindings_page_exposes_customizable_shortcuts(self):
        source = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        start = source.index("def _build_keybindings_page")
        end = source.index("def _build_notifications_page", start)
        page = source[start:end]
        card_start = source.index("def _build_hyprland_keybindings_card")
        card_end = source.index("def _set_hyprland_controls", card_start)
        card = source[card_start:card_end]
        self.assertIn("Customize the keyboard shortcuts", page)
        self.assertIn("Edit any shortcut field and press Enter", page)
        self.assertNotIn("read-only", page.casefold())
        self.assertNotIn("rebinding remain disabled", page.casefold())
        self.assertIn('shortcut.connect("activate", self.apply_keybinding_edit', card)
        self.assertIn("keybindings.apply_binding(", source)

    def test_network_page_exposes_common_and_full_networkmanager_options(self):
        source = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        start = source.index("def _build_network_page")
        end = source.index("def refresh_network", start)
        page = source[start:end]
        for field in (
            "Network name / SSID", "IPv6 method", "Ethernet speed negotiation",
            "Manual link speed", "Duplex mode", "All NetworkManager options",
        ):
            with self.subTest(field=field):
                self.assertIn(field, page)
        network_source = (ROOT / "scripts" / "settings" / "network.py").read_text(encoding="utf-8")
        self.assertIn("IPV6_METHODS =", network_source)
        self.assertIn('"connection", "edit", "uuid", uuid', network_source)

    def test_desktop_app_names_are_short_and_unbranded(self):
        settings_deployer = (ROOT / "scripts" / "install" / "deploy-settings.py").read_text(encoding="utf-8")
        control_deployer = (ROOT / "scripts" / "install" / "deploy-control-center.py").read_text(encoding="utf-8")
        self.assertIn('"Name=Settings\\n"', settings_deployer)
        self.assertIn('"Name=Wallpapers\\n"', settings_deployer)
        self.assertIn('"Name=Control Center\\n"', control_deployer)
        for source in (settings_deployer, control_deployer):
            self.assertNotIn("Name=Arch Hyprland", source)

    def test_waybar_shipped_modules_are_icon_only_and_updates_opens_its_settings_page(self):
        config = json.loads((ROOT / "config/waybar/config.jsonc").read_text(encoding="utf-8"))
        self.assertIn("custom/updates", config["modules-right"])
        expected = {
            "custom/launcher": "≡",
            "hyprland/window": "▣",
            "mpris": "{player_icon}",
            "clock": "{:%a %d %b  %H:%M}",
            "cpu": "◉",
            "memory": "▤",
            "temperature": "♨",
            "disk": "▣",
            "bluetooth": "ᛒ",
            "custom/audio": "{text}",
            "custom/notifications": "{icon}",
            "hyprland/language": "⌨",
            "custom/updates": "{text}",
        }
        for module, icon_format in expected.items():
            with self.subTest(module=module):
                self.assertEqual(config[module]["format"], icon_format)
        self.assertEqual(config["network"]["format-wifi"], "⌁")
        self.assertEqual(config["network"]["format-ethernet"], "↔")
        self.assertEqual(config["network"]["format-disconnected"], "×")
        self.assertIn("--page updates", config["custom/updates"]["on-click"])
        self.assertIn("--indicator", config["custom/updates"]["exec"])
        audio_source = (ROOT / "scripts" / "settings" / "audio.py").read_text(encoding="utf-8")
        self.assertIn('def run_volume_slider()', audio_source)
        self.assertIn("Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)", audio_source)

    def test_clock_is_the_only_text_module_and_uses_large_readable_type(self):
        config = json.loads((ROOT / "config" / "waybar" / "config.jsonc").read_text(encoding="utf-8"))
        self.assertEqual(config["clock"]["format"], "{:%a %d %b  %H:%M}")
        for icon_style, cpu_icon, memory_icon in (
            ("text", "◉", "▤"),
            ("nerd", "", ""),
        ):
            with self.subTest(icon_style=icon_style):
                preferences = waybar.default_preferences()
                preferences["icon_style"] = icon_style
                rendered = waybar._update_config(config, preferences)
                self.assertEqual(rendered["cpu"]["format"], cpu_icon)
                self.assertEqual(rendered["memory"]["format"], memory_icon)
        for theme in ("dark.css",):
            css = (ROOT / "config" / "waybar" / "themes" / theme).read_text(encoding="utf-8")
            self.assertIn("font-size: 24px", css)
        self.assertFalse((ROOT / "config" / "waybar" / "themes" / "light.css").exists())
        renderer = (ROOT / "scripts" / "settings" / "waybar.py").read_text(encoding="utf-8")
        self.assertIn("#clock { font-size: 24px; font-weight: 800;", renderer)
        self.assertIn('module["format"] = "◉" if name == "cpu" else "▤"', renderer)

    def test_login_screen_uses_current_wallpaper_snapshot_and_glass_theme(self):
        app = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        helper = (ROOT / "scripts" / "maintenance" / "sddm-privileged.py").read_text(encoding="utf-8")
        installer = (ROOT / "scripts" / "install" / "install-sddm-helper.sh").read_text(encoding="utf-8")
        qml = (ROOT / "config" / "sddm" / "ouroboros-glass" / "Main.qml").read_text(encoding="utf-8")
        self.assertIn("apply_current_wallpaper_to_login_screen", app)
        self.assertIn("wallpaper_engine.load_preferences()", app)
        self.assertIn("BACKGROUND_ROOT = Path(\"/var/lib/sddm/ouroboros\")", helper)
        self.assertIn('source: "file:///var/lib/sddm/ouroboros/background.png"', qml)
        self.assertIn('source: "file:///var/lib/sddm/ouroboros/crest.svg"', qml)
        self.assertNotIn("source: config.background", qml)
        self.assertIn('color: "#4dffffff"', qml)
        self.assertIn("ouroboros-glass", installer)

    def test_settings_can_open_directly_on_the_updates_page(self):
        app = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        self.assertIn('parser.add_argument(', app)
        self.assertIn('"--page"', app)
        self.assertIn('self.stack.set_visible_child_name(self.initial_page)', app)
        deployer = (ROOT / "scripts" / "install" / "deploy-settings.py").read_text(encoding="utf-8")
        self.assertIn('"VERSION"', deployer)

    def test_sddm_theme_selection_does_not_run_privileged_apply_until_activated(self):
        source = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        start = source.index("    def _build_sddm_page(")
        end = source.index("    def ", start + 8)
        page = source[start:end]
        self.assertIn('"Activate selected theme"', page)
        self.assertNotIn(
            'self._connect_live_control(self.sddm_theme_dropdown, "notify::selected", self.apply_sddm_settings)',
            page,
        )
        self.assertIn(
            'self._connect_live_control(self.sddm_font_dropdown, "notify::selected", self._schedule_sddm_apply)',
            page,
        )

    def test_sddm_privileged_actions_are_debounced_and_run_off_the_gtk_thread(self):
        source = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        self.assertIn("GLib.timeout_add(450, self._apply_sddm_settings_debounced)", source)
        self.assertIn("threading.Thread(", source)
        self.assertIn("GLib.idle_add(complete, result, error)", source)
        self.assertIn("self.sddm_busy", source)
        apply_start = source.index("    def apply_sddm_settings(")
        restore_start = source.index("    def restore_sddm_settings(", apply_start)
        finish = source.index("    def _activate_safely(", restore_start)
        apply_source = source[apply_start:restore_start]
        restore_source = source[restore_start:finish]
        self.assertIn("self._start_sddm_operation(", apply_source)
        self.assertNotIn("result = sddm.apply_settings(payload)", apply_source)
        self.assertIn("self._start_sddm_operation(", restore_source)
        self.assertNotIn("result = sddm.restore_defaults()", restore_source)

    def test_settings_editors_apply_changes_without_manual_apply_buttons(self):
        source = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        for label in ("Apply appearance", "Set default", "Apply preset", "Apply login screen"):
            self.assertNotIn(f'"{label}"', source)
        self.assertIn("def _connect_live_control(", source)
        self.assertIn("self._on_waybar_control_changed", source)
        self.assertIn("self._on_hyprland_control_changed", source)
        self.assertIn("self._on_notification_control_changed", source)
        self.assertIn('"Activate selected theme"', source)
        self.assertIn("self._connect_live_control(self.output_dropdown", source)

    def test_zsh_is_deployed_as_the_verified_default_login_shell(self):
        deployer = (ROOT / "scripts" / "install" / "deploy-settings.py").read_text(encoding="utf-8")
        zshrc = (ROOT / "config" / "zsh" / ".zshrc").read_text(encoding="utf-8")
        self.assertIn('"config/zsh/.zshrc"', deployer)
        self.assertIn("def _configure_zsh(", deployer)
        self.assertIn('[sudo, "-v"]', deployer)
        self.assertIn('[sudo, "-n", chsh, "--shell", zsh, account.pw_name]', deployer)
        self.assertIn('home / ".zshrc"', deployer)
        self.assertIn("compinit", zshrc)
        self.assertIn("SAVEHIST=10000", zshrc)

    def test_waybar_volume_mixer_is_reachable_from_the_panel(self):
        audio_source = (ROOT / "scripts" / "settings" / "audio.py").read_text(encoding="utf-8")
        config = json.loads((ROOT / "config" / "waybar" / "config.jsonc").read_text(encoding="utf-8"))
        audio = config["custom/audio"]
        self.assertIn("--volume", audio["on-click"])
        self.assertIn("--volume", audio["on-click-right"])
        self.assertIn("def run_volume_menu(", audio_source)
        self.assertIn("_choose_fuzzel_option(", audio_source)
        self.assertIn("Set {value}%", audio_source)
        self.assertIn("_fuzzel_position()", audio_source)
        self.assertIn("set_device_volume(", audio_source)
        self.assertIn("set_device_muted(", audio_source)
        self.assertIn("get_device_volume(", audio_source)

    def test_waybar_design_gallery_adds_styles_without_replacing_user_layout(self):
        source = (ROOT / "scripts" / "settings" / "waybar.py").read_text(encoding="utf-8")
        app = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        for style in ("islands", "outline", "compact"):
            self.assertIn(f'"{style}"', source)
            self.assertIn(f'surface_style == "{style}"', source)
        self.assertIn("self.preview_waybar()", app)
        self.assertIn("waybar.apply_surface_style(", app)
        self.assertIn("config.jsonc were not changed", app)
        self.assertIn("Changes are saved and applied to the running panel immediately", app)
    def test_waybar_audio_selector_is_in_the_fixed_panel(self):
        config = json.loads((ROOT / "config" / "waybar" / "config.jsonc").read_text(encoding="utf-8"))
        self.assertIn("custom/audio", config["modules-right"])
        audio = config["custom/audio"]
        self.assertIn("--status", audio["exec"])
        self.assertIn("--volume", audio["on-click-right"])
        self.assertIn("--volume-up", audio["on-scroll-up"])
        self.assertIn("--volume-down", audio["on-scroll-down"])
        self.assertIn("--volume", audio["on-click"])
        self.assertIn("custom/notifications", config["modules-right"])
        self.assertIn("mpris", config["modules-center"])
        self.assertIn("network", config["modules-right"])
        self.assertIn("bluetooth", config["modules-right"])
        self.assertIn("temperature", config["modules-right"])
        self.assertIn("disk", config["modules-right"])
        self.assertIn("/scripts/settings/audio.py", audio["exec"])
        self.assertIn("/scripts/settings/audio.py", audio["on-click"])
        self.assertNotIn("/scripts/customization/", audio["exec"] + audio["on-click"])
        self.assertTrue((ROOT / "scripts" / "settings" / "audio.py").is_file())
        self.assertEqual(audio["return-type"], "json")
        self.assertTrue(config["reload_style_on_change"])

    def test_settings_python_sources_are_syntax_valid(self):
        for relative in (
            "scripts/settings/app.py",
            "scripts/settings/navigation.py",
            "scripts/settings/appearance.py",
            "scripts/settings/audio.py",
            "scripts/settings/network.py",
            "scripts/settings/hyprland.py",
            "scripts/settings/keybindings.py",
            "scripts/settings/accent_portal.py",
            "scripts/settings/notifications.py",
            "scripts/settings/updates.py",
            "scripts/wallpaper/engine.py",
            "scripts/wallpaper/session.py",
            "scripts/wallpaper/app.py",
            "scripts/settings/appearance.py",
        ):
            source = (ROOT / relative).read_text(encoding="utf-8")
            with self.subTest(path=relative):
                ast.parse(source, filename=relative)

    def test_settings_startup_uses_system_fallback_when_appearance_backend_fails(self):
        error = appearance.AppearanceError("GSettings is unavailable")
        with patch.object(settings_app.appearance, "get_mode", side_effect=error):
            self.assertEqual(settings_app._safe_appearance_mode(), ("dark", "GSettings is unavailable"))
        with patch.object(settings_app.appearance, "get_mode", return_value="light"):
            self.assertEqual(settings_app._safe_appearance_mode(), ("dark", None))

    def test_settings_startup_failure_is_logged_privately(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            state = home / ".local" / "state"
            with patch.dict(os.environ, {"HOME": str(home), "XDG_STATE_HOME": str(state)}), \
                 patch.object(settings_app.shutil, "which", return_value=None):
                settings_app._report_startup_failure(RuntimeError("synthetic failure"), "Traceback: synthetic")
            log = state / "arch-hyprland-desktop" / "settings-startup.log"
            self.assertEqual(log.read_text(encoding="utf-8"), "Traceback: synthetic")
            self.assertEqual(log.stat().st_mode & 0o777, 0o600)

    def test_settings_previews_use_wallpaper_accents_not_preset_hues(self):
        palette = {"schema": 1, "source": "wallpaper.png", "mode": "dark",
                   "accent": "#20a080", "secondary": "#36b89a", "fallback_used": False}
        expected = appearance._wallpaper_palette_for_mode(palette, "dark")
        with patch.object(settings_app.waybar, "load_wallpaper_palette", return_value=palette):
            colors = settings_app._settings_preview_palette("dark")
        self.assertEqual(colors[2], expected["surface_tint"])
        self.assertEqual(colors[3], expected["focus"])
        self.assertEqual(colors[4], expected["secondary"])

    def test_settings_and_notification_fallbacks_do_not_define_chromatic_preset_hues(self):
        app = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        notifications = (ROOT / "scripts" / "settings" / "notifications.py").read_text(encoding="utf-8")
        for forbidden in ("#7567d6", "#8d82e8", "#52618d", "#6257ad", "#4f78c9"):
            with self.subTest(color=forbidden):
                self.assertNotIn(forbidden, app)
                self.assertNotIn(forbidden, notifications)
        self.assertIn("outline: 2px solid @accent_color", app)
        self.assertIn("_wallpaper_palette_for_mode(saved, theme)", app)

    def test_settings_application_uses_navigation_model_and_stack_sidebar(self):
        app = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        self.assertIn("navigation.PAGES", app)
        self.assertIn("self._build_network_page()", app)
        self.assertIn("self._build_keybindings_page()", app)
        self.assertIn("self._build_notifications_page()", app)
        self.assertIn("self._build_updates_page()", app)
        wallpaper_app = (ROOT / "scripts" / "wallpaper" / "app.py").read_text(encoding="utf-8")
        self.assertIn("Live-session acceptance", wallpaper_app)
        self.assertIn("session.collect_session()", wallpaper_app)
        self.assertIn("session.collect_wallpaper_state()", wallpaper_app)
        self.assertIn("do not change wallpapers", wallpaper_app)
        self.assertIn("Gtk.StackSidebar()", app)
        self.assertIn("stack_sidebar.set_stack(self.stack)", app)
        self.assertIn("self.stack.add_titled(child, spec.key, spec.title)", app)

    def test_qt_and_fuzzel_base_palettes_are_neutral_until_wallpaper_accents_apply(self):
        for relative in (
            "config/qt-colors/dark.conf",
        ):
            content = (ROOT / relative).read_text(encoding="utf-8")
            colors = re.findall(r"#([0-9a-fA-F]{2})([0-9a-fA-F]{2})([0-9a-fA-F]{2})([0-9a-fA-F]{2})", content)
            self.assertTrue(colors, relative)
            for _alpha, red, green, blue in colors:
                with self.subTest(file=relative, color=(red, green, blue)):
                    self.assertLessEqual(max(int(red, 16), int(green, 16), int(blue, 16)) - min(int(red, 16), int(green, 16), int(blue, 16)), 1)
        for relative in ("config/fuzzel/themes/dark.ini",):
            content = (ROOT / relative).read_text(encoding="utf-8")
            colors = re.findall(r"(?m)^[a-z-]+=([0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?)$", content)
            self.assertTrue(colors, relative)
            for color in colors:
                red, green, blue = (int(color[index:index + 2], 16) for index in (0, 2, 4))
                with self.subTest(file=relative, color=color):
                    self.assertLessEqual(max(red, green, blue) - min(red, green, blue), 1)

    def test_waybar_ships_only_the_dark_portal_stylesheet(self):
        themes = ROOT / "config" / "waybar" / "themes"
        dark_path = themes / "dark.css"
        self.assertTrue(dark_path.is_file())
        self.assertFalse((themes / "light.css").exists())
        stylesheet = dark_path.read_text(encoding="utf-8").lower()
        self.assertIn("#waybar", stylesheet)
        css = re.sub(r"/[*].*?[*]/", "", stylesheet, flags=re.DOTALL)
        forbidden = {"#ffff00", "#ffa500", "#a52a2a", "yellow", "orange", "brown"}
        self.assertFalse(forbidden.intersection(css.split()))

    def test_hyprland_exports_qt_platform_theme_fallbacks(self):
        config = (ROOT / "config" / "hyprland" / "hyprland.lua").read_text(encoding="utf-8")
        self.assertIn('hl.env("QT_QPA_PLATFORMTHEME", "qt5ct:qt6ct")', config)
        self.assertIn('"scripts/wallpaper/engine.py"', (ROOT / "scripts/install/deploy-settings.py").read_text(encoding="utf-8"))
        wallpaper_app = (ROOT / "scripts" / "wallpaper" / "app.py").read_text(encoding="utf-8")
        self.assertIn("Next change:", wallpaper_app)
        self.assertIn('self.window.set_title("Wallpapers")', wallpaper_app)
        self.assertIn('heading = self.label("Wallpapers")', wallpaper_app)
        settings_app = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        self.assertIn('self.window.set_title("Settings")', settings_app)
        self.assertIn('brand.append(self._label("SETTINGS", css_class="settings-brand"))', settings_app)
        self.assertIn("#090c14", wallpaper_app)
        self.assertIn("engine.load_palette()", wallpaper_app)
        self.assertIn("changed::color-scheme", wallpaper_app)
        self.assertIn("monitor_directory", wallpaper_app)
        self.assertNotIn("Fenrir", wallpaper_app)
        self.assertIn("def clear_folder(", wallpaper_app)
        self.assertIn("datetime.fromtimestamp", wallpaper_app)
        self.assertIn('pcall(require, "arch-hyprland-desktop.studio")', config)
        self.assertIn("animation_preset", (ROOT / "scripts/settings/hyprland.py").read_text(encoding="utf-8"))
        settings_app = (ROOT / "scripts/settings/app.py").read_text(encoding="utf-8")
        self.assertIn("apply_waybar_layout_preset", settings_app)
        self.assertIn("move_waybar_module", settings_app)
        self.assertIn('("Surface style", "surface_style", ("Capsule", "Minimal", "Flat", "Translucent", "Islands", "Outline", "Compact"))', settings_app)
        self.assertIn('"surface_style": waybar.SURFACE_STYLES', settings_app)
        self.assertIn("surface_style = preferences[\"surface_style\"]", settings_app)
        self.assertEqual(waybar.SURFACE_STYLES, ("capsule", "minimal", "flat", "translucent", "islands", "outline", "compact"))
        self.assertIn("Custom module order", settings_app)
        self.assertIn("module_sequence", settings_app)
        self.assertIn('notify::selected", self.waybar_module_order_changed', settings_app)
        self.assertIn("def waybar_module_order_changed(", settings_app)
        self.assertIn('"Keyboard and mouse controls"', settings_app)
        self.assertIn("Gtk.SearchEntry()", settings_app)
        self.assertIn("filter_rows", settings_app)
        self.assertIn("Network / transfer speed", settings_app)
        self.assertIn("System temperature", settings_app)
        self.assertIn("self.waybar_module_labels[key] for key in waybar.MODULE_KEYS", settings_app)
        self.assertIn("return self.app.run(argv if argv is not None else [sys.argv[0]])", settings_app)
        self.assertIn("def move_module(", (ROOT / "scripts/settings/waybar.py").read_text(encoding="utf-8"))
        self.assertIn("MODULE_ORDER_PRESETS", (ROOT / "scripts/settings/waybar.py").read_text(encoding="utf-8"))
        self.assertIn('pcall(require, "arch-hyprland-desktop.palette")', config)
        deployer = (ROOT / "scripts/install/deploy-settings.py").read_text(encoding="utf-8")
        self.assertIn('"scripts/settings/hyprland.py"', deployer)
        self.assertIn('"scripts/settings/notifications.py"', deployer)
        self.assertIn('"scripts/settings/updates.py"', deployer)
        self.assertIn('"scripts/settings/keybindings.py"', deployer)
        self.assertIn('"scripts/settings/audio.py"', deployer)
        self.assertIn('"scripts/settings/accent_portal.py"', deployer)

    def test_waybar_studio_initializes_every_numeric_control_it_reads(self):
        app_source = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        expected = {
            "thickness": (64, 80),
            "spacing": (0, 32),
            "module_padding": (0, 24),
            "corner_radius": (0, 24),
        }
        for name, (minimum, maximum) in expected.items():
            with self.subTest(control=name):
                self.assertIn(
                    f'self.waybar_controls["{name}"] = Gtk.SpinButton.new_with_range({minimum}, {maximum}, 1)',
                    app_source,
                )

    def test_settings_labels_wrap_long_words_and_controls_do_not_compete_horizontally(self):
        source = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        self.assertIn("Pango.WrapMode.WORD_CHAR", source)
        self.assertIn("label.set_wrap_mode(", source)
        self.assertIn("label.set_hexpand(True)", source)
        self.assertIn(".settings-card label { min-width: 0; }", source)
        self.assertIn("dropdown, combobox { border-radius: 9px; min-height: 40px; min-width: 0; }", source)
        self.assertIn('output_controls = Gtk.Box(orientation=Gtk.Orientation.VERTICAL', source)
        self.assertIn('input_controls = Gtk.Box(orientation=Gtk.Orientation.VERTICAL', source)
        self.assertIn('profile_controls = Gtk.Box(orientation=Gtk.Orientation.VERTICAL', source)
        self.assertIn('card.append(title)', source)
        self.assertNotIn('profile_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL', source)

    def test_waybar_translucent_preview_uses_the_real_panel_alpha_values(self):
        source = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        self.assertIn("preview_background = background", source)
        self.assertIn('"rgba(12,12,12,0.48)" if theme == "dark"', source)
        self.assertIn('"rgba(246,246,246,0.62)"', source)
        self.assertIn("background: {preview_background}", source)

    def test_waybar_studio_stacks_fields_and_wraps_preview_labels(self):
        source = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        self.assertIn("def _setting_field(self, text: str, control):", source)
        self.assertIn("Gtk.Orientation.VERTICAL, spacing=6", source)
        self.assertIn("self._setting_field(label, control)", source)
        self.assertIn("self._setting_field(self.waybar_module_labels[key], control)", source)
        self.assertIn('preset_controls = Gtk.Box(orientation=Gtk.Orientation.VERTICAL', source)
        self.assertIn('order_editor = Gtk.Box(orientation=Gtk.Orientation.VERTICAL', source)
        self.assertIn('order_actions = Gtk.Box(orientation=Gtk.Orientation.VERTICAL', source)
        self.assertIn("group_orientation = Gtk.Orientation.VERTICAL", source)
        self.assertIn("label.set_wrap_mode(Pango.WrapMode.WORD_CHAR)", source)
        self.assertNotIn('preset_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL', source)
        self.assertNotIn('order_editor = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL', source)

    def test_audio_settings_use_qpwgraph_labels_and_hardware_profile_switches(self):
        source = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        audio_backend = (ROOT / "scripts" / "settings" / "audio.py").read_text(encoding="utf-8")
        self.assertIn('self.audio_hardware_box = Gtk.Box(', source)
        self.assertIn('Gtk.Switch()', source)
        self.assertIn('audio.list_hardware_devices()', source)
        self.assertIn('audio.set_device_profile(', source)
        self.assertIn('audio.remember_audio_profile(', source)
        self.assertIn('audio.display_device_name(device)', source)
        self.assertNotIn('_audio_name_editor', source)
        self.assertNotIn('Save name', source)
        self.assertNotIn('Restore hardware name', source)
        self.assertIn('wpctl', audio_backend)
        self.assertIn('parse_pipewire_audio_graph', audio_backend)
        self.assertIn('set-profile', audio_backend)
        self.assertIn('QPWGraph', audio_backend)

    def test_settings_window_has_readable_proportions_and_no_project_footer_branding(self):
        source = (ROOT / "scripts" / "settings" / "app.py").read_text(encoding="utf-8")
        self.assertIn("self.window.set_default_size(1240, 860)", source)
        self.assertIn("self.window.set_size_request(980, 680)", source)
        self.assertIn("sidebar.set_size_request(252, -1)", source)
        self.assertIn("page.add_css_class(\"settings-page\")", source)
        self.assertIn("settings-page-title", source)
        self.assertIn("scroll.set_overlay_scrolling(False)", source)
        self.assertIn("settings-scroll scrollbar.vertical slider", source)
        self.assertNotIn("M5 · SETTINGS", source)
        self.assertIn("card.set_hexpand(True)", source)

    def test_unified_installer_previews_and_deploys_settings(self):
        installer = (ROOT / "install.sh").read_text(encoding="utf-8")
        self.assertIn('python "$ROOT/scripts/install/deploy-settings.py" --dry-run', installer)
        self.assertIn('python "$ROOT/scripts/install/deploy-settings.py"', installer)
        self.assertIn("scripts/install/deploy-settings.py", installer.split("for required in", 1)[1].split("; do", 1)[0])


if __name__ == "__main__":
    unittest.main()
