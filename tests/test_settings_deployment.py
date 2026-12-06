from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "scripts" / "install" / "deploy-settings.py"


class SettingsDeploymentTests(unittest.TestCase):
    def test_zsh_login_shell_change_uses_interactive_sudo_then_noninteractive_chsh(self):
        source = DEPLOY.read_text(encoding="utf-8")
        start = source.index("def _configure_zsh(")
        end = source.index("\ndef _safe_path(", start)
        block = source[start:end]
        self.assertIn('sudo = shutil.which("sudo", path="/usr/bin:/bin")', block)
        self.assertIn('[sudo, "-v"]', block)
        self.assertIn("stdin=None", block)
        self.assertIn('[sudo, "-n", chsh, "--shell", zsh, account.pw_name]', block)
        self.assertIn("stdin=subprocess.DEVNULL", block)
        self.assertNotIn('[chsh, "--shell", zsh, account.pw_name]', block)
    def test_power_menu_desktop_entry_uses_real_line_breaks(self):
        source = DEPLOY.read_text(encoding="utf-8")
        block = source.split("power_menu_desktop = (", 1)[1].split(
            "    backup = _atomic_write(power_menu_entry", 1
        )[0]
        self.assertIn('"[Desktop Entry]\\n"', block)
        self.assertNotIn('"[Desktop Entry]\\\\n"', block)

    def test_accent_backend_starts_as_a_supervised_user_service(self):
        import importlib.util
        from unittest.mock import patch

        spec = importlib.util.spec_from_file_location("deploy_settings_backend", DEPLOY)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        completed = subprocess.CompletedProcess(
            args=["systemctl"], returncode=0, stdout="", stderr=""
        )
        environment = {
            "HOME": "/tmp/test-home",
            "XDG_RUNTIME_DIR": "/tmp/test-runtime",
            "DBUS_SESSION_BUS_ADDRESS": "unix:path=/tmp/test-bus",
        }
        with patch.object(module.shutil, "which", return_value="/usr/bin/systemctl"), \
             patch.dict(os.environ, environment), \
             patch.object(module.subprocess, "run", return_value=completed) as run:
            self.assertTrue(module.activate_accent_backend())

        commands = [call.args[0] for call in run.call_args_list]
        self.assertEqual(
            commands,
            [
                ["/usr/bin/systemctl", "--user", "daemon-reload"],
                ["/usr/bin/systemctl", "--user", "enable", "arch-hyprland-accent-portal.service"],
                ["/usr/bin/systemctl", "--user", "restart", "arch-hyprland-accent-portal.service"],
            ],
        )
        self.assertTrue(all(call.kwargs["timeout"] == 22 for call in run.call_args_list))
        self.assertTrue(all(call.kwargs["env"]["DBUS_SESSION_BUS_ADDRESS"] == environment["DBUS_SESSION_BUS_ADDRESS"] for call in run.call_args_list))

    def test_accent_backend_activation_fails_closed_without_systemd_session(self):
        import importlib.util
        from unittest.mock import patch

        spec = importlib.util.spec_from_file_location("deploy_settings_no_systemd", DEPLOY)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with patch.object(module.shutil, "which", return_value=None):
            self.assertFalse(module.activate_accent_backend())
        with patch.object(module.shutil, "which", return_value="/usr/bin/systemctl"), \
             patch.dict(os.environ, {"XDG_RUNTIME_DIR": ""}):
            self.assertFalse(module.activate_accent_backend())

    def test_required_user_auto_update_timer_is_enabled_and_verified_active(self):
        import importlib.util
        from unittest.mock import patch

        spec = importlib.util.spec_from_file_location("deploy_settings_update_timer", DEPLOY)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        success = subprocess.CompletedProcess(args=["systemctl"], returncode=0, stdout="", stderr="")
        with patch.object(module.subprocess, "run", return_value=success) as run:
            module._enable_required_user_auto_update_timer("/usr/bin/systemctl")

        commands = [call.args[0] for call in run.call_args_list]
        self.assertEqual(
            commands,
            [
                ["/usr/bin/systemctl", "--user", "daemon-reload"],
                ["/usr/bin/systemctl", "--user", "enable", "--now", "arch-hyprland-auto-update-user.timer"],
                ["/usr/bin/systemctl", "--user", "is-enabled", "--quiet", "arch-hyprland-auto-update-user.timer"],
                ["/usr/bin/systemctl", "--user", "is-active", "--quiet", "arch-hyprland-auto-update-user.timer"],
            ],
        )
        self.assertTrue(all(call.kwargs["shell"] is False for call in run.call_args_list))
        self.assertTrue(all(call.kwargs["stdin"] == subprocess.DEVNULL for call in run.call_args_list))

    def test_required_user_auto_update_timer_fails_deployment_when_not_active(self):
        import importlib.util
        from unittest.mock import patch

        spec = importlib.util.spec_from_file_location("deploy_settings_update_timer_failure", DEPLOY)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        success = subprocess.CompletedProcess(args=["systemctl"], returncode=0, stdout="", stderr="")
        inactive = subprocess.CompletedProcess(
            args=["systemctl"], returncode=1, stdout="", stderr="inactive"
        )
        with patch.object(module.subprocess, "run", side_effect=[success, success, success, inactive]):
            with self.assertRaisesRegex(module.DeploymentError, "timer is active"):
                module._enable_required_user_auto_update_timer("/usr/bin/systemctl")

    def test_dry_run_does_not_create_user_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            env = {**os.environ, "HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config")}
            result = subprocess.run(
                [sys.executable, str(DEPLOY), "--dry-run"],
                check=False, capture_output=True, text=True, env=env, timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("PLAN ONLY", result.stdout)
            self.assertFalse((home / ".config").exists())
            self.assertFalse((home / ".local").exists())

    def test_settings_only_dry_run_does_not_create_user_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            env = {**os.environ, "HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config")}
            result = subprocess.run(
                [sys.executable, str(DEPLOY), "--settings-only", "--dry-run"],
                check=False, capture_output=True, text=True, env=env, timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Waybar Power Menu module", result.stdout)
            self.assertIn("accent portal backend", result.stdout)
            self.assertIn("Ouroboros-Obsidian", result.stdout)
            self.assertNotIn("Waybar files:", result.stdout)
            self.assertFalse((home / ".config").exists())
            self.assertFalse((home / ".local").exists())

    def test_dry_run_still_rejects_configuration_outside_the_user_home(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            env = {**os.environ, "HOME": str(home), "XDG_CONFIG_HOME": "/mnt/storage/forbidden"}
            result = subprocess.run(
                [sys.executable, str(DEPLOY), "--dry-run"],
                check=False, capture_output=True, text=True, env=env, timeout=10,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("outside the user's home", result.stderr)
            self.assertFalse((home / ".local").exists())

    def test_gtk_theme_deployment_refuses_a_symlinked_destination(self):
        import importlib.util
        from unittest.mock import patch

        spec = importlib.util.spec_from_file_location("deploy_settings_gtk_safety", DEPLOY)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            outside = Path(temporary) / "outside"
            outside.mkdir()
            legacy_root = home / ".themes"
            legacy_root.mkdir()
            link = legacy_root / "Ouroboros-Obsidian"
            link.symlink_to(outside, target_is_directory=True)
            payload = {
                relative: module._source_bytes(ROOT, relative)
                for relative in module.SOURCE_FILES
            }
            with self.assertRaises(module.DeploymentError):
                module._install_gtk_theme(payload, home / ".local/share", home, {})
            self.assertTrue(link.is_symlink())
            self.assertTrue(outside.is_dir())

    def test_gtk_theme_replacement_does_not_follow_nested_symlinks(self):
        import importlib.util
        from unittest.mock import patch

        spec = importlib.util.spec_from_file_location("deploy_settings_gtk_nested_symlink", DEPLOY)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            home.mkdir()
            outside = Path(temporary) / "outside"
            outside.mkdir()
            protected = outside / "gtk.css"
            protected.write_text("external theme must remain untouched\n", encoding="utf-8")
            theme_root = home / ".themes" / "Ouroboros-Obsidian"
            (theme_root / "gtk-4.0").mkdir(parents=True)
            (theme_root / "gtk-3.0").symlink_to(outside, target_is_directory=True)
            payload = {
                relative: module._source_bytes(ROOT, relative)
                for relative in module.SOURCE_FILES
            }
            with patch.object(module.os, "geteuid", return_value=1000):
                module._install_gtk_theme(payload, home / ".local/share", home, {})
            self.assertFalse((theme_root / "gtk-3.0").is_symlink())
            self.assertTrue((theme_root / "gtk-3.0/gtk.css").is_file())
            self.assertEqual(protected.read_text(encoding="utf-8"), "external theme must remain untouched\n")
            backups = list(theme_root.parent.glob("Ouroboros-Obsidian.backup.*"))
            self.assertEqual(len(backups), 1)
            self.assertTrue((backups[0] / "gtk-3.0").is_symlink())

    def test_settings_only_apply_preserves_waybar_wallpaper_and_services(self):
        import importlib.util
        import json
        from unittest.mock import patch

        spec = importlib.util.spec_from_file_location("deploy_settings_only", DEPLOY)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            waybar = home / ".config/waybar"
            systemd = home / ".config/systemd/user"
            applications = home / ".local/share/applications"
            waybar.mkdir(parents=True)
            systemd.mkdir(parents=True)
            applications.mkdir(parents=True)
            (waybar / "config.jsonc").write_text('{"position":"bottom","modules-left":["custom/user"],"modules-center":["clock"],"modules-right":["tray"],"custom/audio":{},"custom/updates":{},"user":"keep"}\n', encoding="utf-8")
            (waybar / "style.css").write_text("/* keep Waybar appearance */\n", encoding="utf-8")
            (systemd / "arch-hyprland-wallpaper.timer").write_text("user timer\n", encoding="utf-8")
            (systemd / "arch-hyprland-wallpaper-restore.service").write_text("user restore unit\n", encoding="utf-8")
            wallpaper_entry = applications / "org.archhyprland.Wallpaper.desktop"
            wallpaper_entry.write_text("user wallpaper launcher\n", encoding="utf-8")
            settings_entry = applications / "org.archhyprland.Settings.desktop"
            settings_entry.write_text("old Settings launcher\n", encoding="utf-8")
            portal_config = home / ".config/xdg-desktop-portal/hyprland-portals.conf"
            portal_config.parent.mkdir(parents=True)
            portal_config.write_text(
                "[preferred]\ndefault=hyprland;gtk;\n"
                "org.freedesktop.impl.portal.FileChooser=gtk;\n",
                encoding="utf-8",
            )
            with patch.dict(os.environ, {
                "XDG_CONFIG_HOME": str(home / ".config"),
                "XDG_DATA_HOME": str(home / ".local/share"),
                "XDG_DATA_DIRS": "/opt/test/share:/usr/local/share:/usr/share",
            }), patch.object(module.os, "geteuid", return_value=1000), patch.object(module, "reload_waybar") as reload, patch.object(module, "activate_accent_backend", return_value=True) as backend_start, patch.object(module, "reload_desktop_portal", return_value=False) as portal_reload, patch.object(module, "_configure_zsh", return_value=None), patch.object(module, "_restart_wireplumber_if_active", return_value=None) as wireplumber_restart, patch.object(module, "_refresh_appearance", return_value=True) as appearance_refresh:
                result = module.deploy(ROOT, home, settings_only=True)
                appearance_refresh.assert_called_once()
                wireplumber_restart.assert_called_once()

            self.assertTrue((result["release"] / "scripts/settings/app.py").is_file())
            self.assertTrue((result["release"] / "scripts/settings/accent_portal.py").is_file())
            self.assertTrue((home / ".local/share/themes/Ouroboros-Obsidian/gtk-4.0/gtk-dark.css").is_file())
            self.assertTrue((home / ".themes/Ouroboros-Obsidian/gtk-3.0/gtk.css").is_file())
            self.assertTrue((applications / "org.archhyprland.Settings.desktop").is_file())
            descriptor = home / ".local/share/xdg-desktop-portal/portals/archhyprland.portal"
            service = home / ".local/share/dbus-1/services/org.freedesktop.impl.portal.desktop.archhyprland.service"
            self.assertIn("org.freedesktop.impl.portal.Settings", descriptor.read_text(encoding="utf-8"))
            service_text = service.read_text(encoding="utf-8")
            self.assertIn("accent_portal.py", service_text)
            self.assertIn("SystemdService=arch-hyprland-accent-portal.service", service_text)
            backend_unit = systemd / "arch-hyprland-accent-portal.service"
            backend_unit_text = backend_unit.read_text(encoding="utf-8")
            self.assertIn("Type=dbus", backend_unit_text)
            self.assertIn("BusName=org.freedesktop.impl.portal.desktop.archhyprland", backend_unit_text)
            self.assertIn("Restart=on-failure", backend_unit_text)
            self.assertIn("WantedBy=default.target", backend_unit_text)
            dropin = home / ".config/systemd/user/xdg-desktop-portal.service.d/20-arch-hyprland-accent.conf"
            dropin_text = dropin.read_text(encoding="utf-8")
            self.assertIn("XDG_DATA_DIRS=", dropin_text)
            self.assertIn(str(home / ".local/share"), dropin_text)
            self.assertIn("/opt/test/share:/usr/local/share:/usr/share", dropin_text)
            self.assertIn("org.freedesktop.impl.portal.Settings=archhyprland;gtk;", portal_config.read_text(encoding="utf-8"))
            self.assertIn("org.freedesktop.impl.portal.FileChooser=gtk;", portal_config.read_text(encoding="utf-8"))
            portal_backups = list(portal_config.parent.glob("hyprland-portals.conf.backup.*"))
            self.assertEqual(len(portal_backups), 1)
            self.assertTrue(portal_reload.called)
            self.assertTrue(backend_start.called)
            settings_backups = list(applications.glob("org.archhyprland.Settings.desktop.backup.*"))
            self.assertEqual(len(settings_backups), 1)
            self.assertEqual(settings_backups[0].read_text(encoding="utf-8"), "old Settings launcher\n")
            waybar_config = json.loads((waybar / "config.jsonc").read_text(encoding="utf-8"))
            self.assertEqual(waybar_config["position"], "bottom")
            self.assertEqual(waybar_config["modules-left"], ["custom/power-menu", "custom/user"])
            self.assertNotIn("custom/power-menu", waybar_config["modules-right"])
            self.assertIn("scripts/power_menu/app.py", waybar_config["custom/power-menu"]["on-click"])
            self.assertEqual(waybar_config["user"], "keep")
            self.assertEqual((waybar / "style.css").read_text(encoding="utf-8"), "/* keep Waybar appearance */\n")
            self.assertEqual((systemd / "arch-hyprland-wallpaper.timer").read_text(encoding="utf-8"), "user timer\n")
            self.assertEqual((systemd / "arch-hyprland-wallpaper-restore.service").read_text(encoding="utf-8"), "user restore unit\n")
            self.assertEqual(wallpaper_entry.read_text(encoding="utf-8"), "user wallpaper launcher\n")
            reload.assert_called_once()

    def test_apply_deploys_waybar_and_settings_with_backups(self):
        import importlib.util
        from unittest.mock import patch
        import json

        spec = importlib.util.spec_from_file_location("deploy_settings", DEPLOY)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            config = home / ".config"
            waybar = config / "waybar"
            waybar.mkdir(parents=True)
            old_style = waybar / "style.css"
            old_style.write_text("/* user stylesheet */\n", encoding="utf-8")
            with patch.dict(os.environ, {
                "XDG_CONFIG_HOME": str(home / ".config"),
                "XDG_DATA_HOME": str(home / ".local/share"),
                "XDG_DATA_DIRS": "/opt/test/share:/usr/local/share:/usr/share",
            }), patch.object(module.os, "geteuid", return_value=1000), patch.object(module, "reload_waybar"), patch.object(module, "activate_accent_backend", return_value=True), patch.object(module, "reload_desktop_portal"), patch.object(module, "_configure_zsh", return_value=None), patch.object(module, "_restart_wireplumber_if_active", return_value=None) as wireplumber_restart, patch.object(module, "_refresh_appearance", return_value=True) as appearance_refresh, patch.object(module, "_enable_required_user_auto_update_timer") as update_timer:
                module.deploy(ROOT, home)
                wireplumber_restart.assert_called_once()
                appearance_refresh.assert_called_once()

            config_data = json.loads((waybar / "config.jsonc").read_text(encoding="utf-8"))
            self.assertIn("custom/audio", config_data["modules-right"])
            self.assertIn("custom/notifications", config_data["modules-right"])
            self.assertIn("network", config_data["modules-right"])
            self.assertIn("mpris", config_data["modules-center"])
            self.assertTrue(config_data["reload_style_on_change"])
            self.assertIn("--status", config_data["custom/audio"]["exec"])
            self.assertIn("--volume", config_data["custom/audio"]["on-click"])
            self.assertIn("--volume", config_data["custom/audio"]["on-click-right"])
            self.assertIn("--volume-up", config_data["custom/audio"]["on-scroll-up"])
            self.assertIn("--volume-down", config_data["custom/audio"]["on-scroll-down"])
            self.assertIn("custom/power-menu", config_data["modules-left"])
            self.assertNotIn("custom/power-menu", config_data["modules-right"])
            self.assertIn("scripts/power_menu/app.py", config_data["custom/power-menu"]["on-click"])
            self.assertTrue((waybar / "style.css").is_file())
            self.assertFalse((waybar / "style-dark.css").exists())
            self.assertFalse((waybar / "style-light.css").exists())
            self.assertTrue((home / ".local/share/themes/Ouroboros-Obsidian/gtk-3.0/gtk-dark.css").is_file())
            self.assertTrue((home / ".themes/Ouroboros-Obsidian/index.theme").is_file())
            deployed_style = old_style.read_text(encoding="utf-8")
            self.assertIn("font-family:", deployed_style)
            self.assertIn("52px 52px", deployed_style)
            self.assertIn("BEGIN ARCH HYPRLAND WALLPAPER PALETTE", deployed_style)
            self.assertNotIn("style-light.css", deployed_style)
            backups = list(waybar.glob("style.css.backup.*"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_text(encoding="utf-8"), "/* user stylesheet */\n")
            entry = home / ".local/share/applications/org.archhyprland.Settings.desktop"
            self.assertTrue(entry.is_file())
            self.assertIn("Name=Settings", entry.read_text(encoding="utf-8"))
            self.assertTrue((home / ".local/share/xdg-desktop-portal/portals/archhyprland.portal").is_file())
            self.assertTrue((home / ".local/share/dbus-1/services/org.freedesktop.impl.portal.desktop.archhyprland.service").is_file())
            self.assertNotIn("Name=Arch Hyprland", entry.read_text(encoding="utf-8"))
            bundle = home / ".local/lib/arch-hyprland-desktop/settings/current/scripts/settings"
            self.assertTrue((bundle / "navigation.py").is_file())
            self.assertTrue((bundle / "waybar.py").is_file())
            self.assertTrue((bundle / "notifications.py").is_file())
            self.assertTrue((bundle / "updates.py").is_file())
            self.assertTrue((bundle / "keybindings.py").is_file())
            self.assertTrue((bundle / "sddm.py").is_file())
            release_root = home / ".local/lib/arch-hyprland-desktop/settings/current"
            self.assertTrue((release_root / "VERSION").is_file())
            from scripts.settings import keybindings
            tracked_profile = home / ".local/lib/arch-hyprland-desktop/settings/current/config/hyprland/hyprland.lua"
            self.assertTrue(tracked_profile.is_file())
            self.assertEqual(len(keybindings.load_keybindings(tracked_profile.parents[2])), 42)
            wallpaper_bundle = home / ".local/lib/arch-hyprland-desktop/settings/current/scripts/wallpaper"
            self.assertTrue((wallpaper_bundle / "engine.py").is_file())
            self.assertTrue((wallpaper_bundle / "session.py").is_file())
            self.assertTrue((wallpaper_bundle / "app.py").is_file())
            wallpaper_entry = home / ".local/share/applications/org.archhyprland.Wallpaper.desktop"
            self.assertTrue(wallpaper_entry.is_file())
            wallpaper_text = wallpaper_entry.read_text(encoding="utf-8")
            self.assertIn("Name=Wallpapers", wallpaper_text)
            self.assertNotIn("Name=Arch Hyprland Wallpaper", wallpaper_text)
            self.assertEqual(wallpaper_text.splitlines()[0], "[Desktop Entry]")
            self.assertIn("Exec=", wallpaper_text)
            self.assertIn("Categories=Settings;DesktopSettings;", wallpaper_text)
            units = home / ".config/systemd/user"
            self.assertTrue((units / "arch-hyprland-awww.service").is_file())
            waybar_service = units / "arch-hyprland-waybar.service"
            self.assertTrue(waybar_service.is_file())
            waybar_service_text = waybar_service.read_text(encoding="utf-8")
            self.assertIn("ExecStart=/usr/bin/waybar", waybar_service_text)
            self.assertIn("Restart=on-failure", waybar_service_text)
            self.assertTrue((units / "arch-hyprland-wallpaper.service").is_file())
            self.assertTrue((units / "arch-hyprland-wallpaper.timer").is_file())
            restore_unit = units / "arch-hyprland-wallpaper-restore.service"
            self.assertTrue(restore_unit.is_file())
            restore_text = restore_unit.read_text(encoding="utf-8")
            self.assertIn("After=graphical-session.target arch-hyprland-awww.service", restore_text)
            self.assertIn("Requires=arch-hyprland-awww.service", restore_text)
            self.assertIn("--restore", restore_text)
            self.assertIn("WantedBy=graphical-session.target", restore_text)


    def test_waybar_deployment_merges_audio_actions_without_replacing_user_layout(self):
        import importlib.util
        import json

        spec = importlib.util.spec_from_file_location("deploy_settings_merge", DEPLOY)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        template = json.loads((ROOT / "config/waybar/config.jsonc").read_text(encoding="utf-8"))
        existing = {
            "position": "bottom",
            "height": 44,
            "modules-left": ["custom/favourite", "hyprland/workspaces"],
            "modules-center": ["clock"],
            "modules-right": ["network", "custom/audio", "custom/example"],
            "cpu": {"format": "CPU {usage}%", "interval": 7},
            "memory": {"format": "RAM {used}", "interval": 9},
            "network": {"format-wifi": "Wi-Fi: {essid}", "format-ethernet": "Ethernet {ifname}"},
            "custom/audio": {
                "format": "CUSTOM AUDIO",
                "tooltip": True,
                "on-click": "old-selector",
                "custom-user-field": "keep",
            },
            "custom/example": {"format": "Keep me"},
            "custom/private": {"exec": "user-command"},
            "tray": {"spacing": 5, "show-passive-items": False, "icon-size": 32},
        }
        default_bytes = json.dumps(template).encode("utf-8")
        existing_bytes = json.dumps(existing).encode("utf-8")
        rendered = json.loads(module._merge_waybar_config(default_bytes, existing_bytes))
        self.assertEqual(rendered["position"], "bottom")
        self.assertEqual(rendered["height"], 64)
        self.assertEqual(rendered["modules-left"], ["custom/power-menu", "custom/favourite", "hyprland/workspaces"])
        self.assertEqual(rendered["modules-center"], existing["modules-center"])
        self.assertEqual(rendered["modules-right"], [*existing["modules-right"], "custom/updates"])
        self.assertNotIn("custom/power-menu", rendered["modules-right"])
        self.assertEqual(rendered["custom/example"], existing["custom/example"])
        self.assertEqual(rendered["custom/private"], existing["custom/private"])
        self.assertEqual(rendered["tray"]["icon-size"], 52)
        self.assertEqual(rendered["tray"]["spacing"], 5)
        self.assertFalse(rendered["tray"]["show-passive-items"])
        self.assertEqual(rendered["custom/audio"]["format"], "{text}")
        self.assertEqual(rendered["cpu"]["format"], template["cpu"]["format"])
        self.assertEqual(rendered["cpu"]["interval"], 7)
        self.assertEqual(rendered["memory"]["format"], template["memory"]["format"])
        self.assertEqual(rendered["memory"]["interval"], 9)
        self.assertEqual(rendered["network"]["format-wifi"], template["network"]["format-wifi"])
        self.assertEqual(rendered["network"]["format-ethernet"], template["network"]["format-ethernet"])
        self.assertEqual(rendered["custom/audio"]["custom-user-field"], "keep")
        self.assertIn("--volume", rendered["custom/audio"]["on-click"])
        self.assertIn("--volume", rendered["custom/audio"]["on-click-right"])
        self.assertIn("--volume-up", rendered["custom/audio"]["on-scroll-up"])
        self.assertIn("--volume-down", rendered["custom/audio"]["on-scroll-down"])
        self.assertEqual(rendered["custom/updates"]["format"], "{text}")
        self.assertIn("--indicator", rendered["custom/updates"]["exec"])
        self.assertIn("scripts/power_menu/app.py", rendered["custom/power-menu"]["on-click"])
        self.assertEqual(rendered["custom/power-menu"]["format"], "⏻")
        self.assertEqual(rendered["custom/power-menu"]["interval"], "once")
        self.assertIn("printf", rendered["custom/power-menu"]["exec"])
        self.assertIn("--page updates", rendered["custom/updates"]["on-click"])
        self.assertEqual(rendered["clock"]["format"], "{:%a %d %b  %H:%M}")
        self.assertEqual(rendered["network"]["format-wifi"], "⌁")

    def test_waybar_deployment_rejects_jsonc_without_modifying_it(self):
        import importlib.util

        spec = importlib.util.spec_from_file_location("deploy_settings_jsonc", DEPLOY)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with self.assertRaises(module.DeploymentError):
            module._merge_waybar_config(
                (ROOT / "config/waybar/config.jsonc").read_bytes(),
                b'{/* custom JSONC */"modules-left": []}',
            )

    def test_zsh_deployment_preserves_user_config_outside_managed_block(self):
        import importlib.util

        spec = importlib.util.spec_from_file_location("deploy_zsh_merge", DEPLOY)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        begin = b"# >>> Ouroboros managed Zsh configuration >>>"
        end = b"# <<< Ouroboros managed Zsh configuration <<<"
        original = (
            b"# My personal terminal settings\n"
            b"export EDITOR=nvim\n"
            + begin + b"\nalias old=old\n" + end + b"\n"
            b"source ~/.zshrc.local\n"
        )
        payload = begin + b"\nsetopt AUTO_CD\nalias ll='ls -lah'\n" + end + b"\n"
        merged = module._merge_managed_zshrc(original, payload)
        self.assertIn(b"export EDITOR=nvim", merged)
        self.assertIn(b"source ~/.zshrc.local", merged)
        self.assertIn(b"setopt AUTO_CD", merged)
        shipped_zsh = (ROOT / "config/zsh/.zshrc").read_bytes()
        self.assertIn(b"vcs_info", shipped_zsh)
        self.assertIn(b"PROMPT=", shipped_zsh)
        self.assertIn(b"fastfetch --logo arch", shipped_zsh)
        self.assertNotIn(b"alias old=old", merged)
        self.assertEqual(merged.count(begin), 1)
        self.assertEqual(merged.count(end), 1)

    def test_zsh_deployment_appends_to_unmanaged_user_config(self):
        import importlib.util

        spec = importlib.util.spec_from_file_location("deploy_zsh_append", DEPLOY)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        original = b"export EDITOR=nvim\n# keep all my aliases\n"
        payload = (
            b"# >>> Ouroboros managed Zsh configuration >>>\n"
            b"setopt AUTO_CD\n"
            b"# <<< Ouroboros managed Zsh configuration <<<\n"
        )
        merged = module._merge_managed_zshrc(original, payload)
        self.assertTrue(merged.startswith(original))
        self.assertIn(b"setopt AUTO_CD", merged)

    def test_zsh_deployment_refuses_a_partial_managed_block(self):
        import importlib.util

        spec = importlib.util.spec_from_file_location("deploy_zsh_partial", DEPLOY)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with self.assertRaises(module.DeploymentError):
            module._merge_managed_zshrc(
                b"# >>> Ouroboros managed Zsh configuration >>>\nsetopt AUTO_CD\n",
                b"# >>> Ouroboros managed Zsh configuration >>>\nsetopt AUTO_CD\n"
                b"# <<< Ouroboros managed Zsh configuration <<<\n",
            )

    def test_full_deployment_honors_custom_xdg_data_home_for_all_launchers(self):
        import importlib.util
        from unittest.mock import patch

        spec = importlib.util.spec_from_file_location("deploy_settings_xdg_data", DEPLOY)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            data_home = home / "custom-data"
            home.mkdir()
            environment = {
                "XDG_CONFIG_HOME": str(home / ".config"),
                "XDG_DATA_HOME": str(data_home),
                "XDG_DATA_DIRS": "/usr/local/share:/usr/share",
            }
            with patch.dict(os.environ, environment), \
                 patch.object(module.os, "geteuid", return_value=1000), \
                 patch.object(module, "reload_waybar"), \
                 patch.object(module, "activate_accent_backend", return_value=True), \
                 patch.object(module, "reload_desktop_portal", return_value=False), \
                 patch.object(module, "_configure_zsh", return_value=None), \
                 patch.object(module, "_refresh_appearance", return_value=True), \
                 patch.object(module.shutil, "which", side_effect=lambda name, path=None: "/usr/bin/systemctl" if name == "systemctl" else None), \
                 patch.object(module, "_enable_required_user_auto_update_timer"):
                module.deploy(ROOT, home)

            for app in ("Settings", "PowerMenu", "Wallpaper"):
                entry = data_home / "applications" / f"org.archhyprland.{app}.desktop"
                self.assertTrue(entry.is_file(), str(entry))
            image_viewer = data_home / "applications/org.ouroboros.ImageViewer.desktop"
            self.assertTrue(image_viewer.is_file(), str(image_viewer))
            entry_text = image_viewer.read_text(encoding="utf-8")
            self.assertIn("Name=Image Viewer", entry_text)
            self.assertIn("%F", entry_text)
            self.assertIn("MimeType=image/png;", entry_text)
            self.assertFalse((home / ".local/share/applications").exists())

if __name__ == "__main__":
    unittest.main()
