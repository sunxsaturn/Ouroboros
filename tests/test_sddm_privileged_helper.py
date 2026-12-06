import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
HELPER_PATH = ROOT / "scripts" / "maintenance" / "sddm-privileged.py"
spec = importlib.util.spec_from_file_location("ouroboros_sddm_privileged", HELPER_PATH)
helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)


class SDDMPrivilegedHelperTests(unittest.TestCase):
    def test_global_dropin_contains_only_allowlisted_theme_appearance_keys(self):
        text = helper._theme_ini("breeze", "Noto Sans", "Adwaita", 28).decode("utf-8")
        self.assertEqual(
            text,
            "[Theme]\nCurrent=breeze\nFont=Noto Sans\nCursorTheme=Adwaita\nCursorSize=28\n",
        )
        for forbidden in ("Autologin", "HaltCommand", "RebootCommand", "DisplayServer", "Session"):
            self.assertNotIn(forbidden, text)

    def test_global_dropin_omits_unspecified_font_and_cursor_theme(self):
        text = helper._theme_ini("breeze", "", "", 24).decode("utf-8")
        self.assertEqual(text, "[Theme]\nCurrent=breeze\nCursorSize=24\n")

    def test_background_override_preserves_unrelated_theme_options(self):
        with tempfile.TemporaryDirectory() as temporary:
            theme = Path(temporary)
            existing = theme / "theme.conf.user"
            existing.write_text(
                "[General]\nbackground=old.png\nshowClock=true\n\n[Login]\nlogo=logo.png\n",
                encoding="utf-8",
            )
            def fake_read(path, _limit):
                return (path.read_bytes() if path.exists() else None, 0o644)
            with patch.object(helper, "_read_file", side_effect=fake_read):
                path, payload = helper._update_background_override(
                    theme, "theme.conf", "General", "background", "/var/lib/sddm/ouroboros/background.png"
                )
        result = payload.decode("utf-8")
        self.assertEqual(path, existing)
        self.assertIn("background=/var/lib/sddm/ouroboros/background.png", result)
        self.assertIn("showClock=true", result)
        self.assertIn("[Login]\nlogo=logo.png", result)
        self.assertNotIn("old.png", result)

    def test_background_override_adds_only_the_declared_section_and_key(self):
        with tempfile.TemporaryDirectory() as temporary:
            theme = Path(temporary)
            def fake_read(path, _limit):
                return (None, 0o644)
            with patch.object(helper, "_read_file", side_effect=fake_read):
                _path, payload = helper._update_background_override(
                    theme, "theme.conf", "General", "background", "/var/lib/sddm/ouroboros/background.webp"
                )
        self.assertEqual(
            payload.decode("utf-8"),
            "[General]\nbackground=/var/lib/sddm/ouroboros/background.webp\n",
        )

    def test_ouroboros_cursor_validation_accepts_only_the_owned_greeter_snapshot(self):
        import os
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            cursor_root = root / "icons"
            cursor = cursor_root / "Ouroboros-Cursor"
            (cursor / "cursors").mkdir(parents=True)
            (cursor / "index.theme").write_text("[Icon Theme]\nName=Ouroboros Cursor\n", encoding="utf-8")
            (cursor / "cursors/left_ptr").write_bytes(b"cursor")
            with patch.object(helper, "SDDM_CURSOR_ROOT", cursor_root):
                self.assertEqual(helper._validate_cursor("Ouroboros-Cursor", os.getuid()), "Ouroboros-Cursor")
                with self.assertRaises(helper.Refusal):
                    helper._validate_cursor("Missing-Cursor", os.getuid())

    def test_recovery_path_allowlist_rejects_arbitrary_system_files(self):
        self.assertEqual(helper._validate_managed_target(str(helper.CONF_PATH)), helper.CONF_PATH)
        for forbidden in ("/etc/sddm.conf", "/etc/passwd", "/mnt/storage/secret"):
            with self.subTest(forbidden=forbidden):
                with self.assertRaises(helper.Refusal):
                    helper._validate_managed_target(forbidden)

    def test_image_reader_accepts_owned_png_and_rejects_symlinks(self):
        import os
        import pwd
        import tempfile
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary)
            image = home / "wall.png"
            image.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 16)
            fake_user = SimpleNamespace(pw_dir=str(home), pw_uid=os.getuid())
            with patch.object(helper.pwd, "getpwuid", return_value=fake_user):
                payload, suffix = helper._read_user_image(str(image), os.getuid())
                self.assertEqual(suffix, ".png")
                self.assertEqual(payload, image.read_bytes())
                link = home / "linked.png"
                link.symlink_to(image)
                with self.assertRaises(helper.Refusal):
                    helper._read_user_image(str(link), os.getuid())

    def test_image_reader_accepts_owned_wallpaper_outside_home_on_a_mounted_volume(self):
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = root / "home"
            mounted_volume = root / "wallpapers"
            home.mkdir()
            mounted_volume.mkdir()
            image = mounted_volume / "current.png"
            image.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 16)
            payload, suffix = helper._read_user_image(str(image), os.getuid())
            self.assertEqual(suffix, ".png")
            self.assertEqual(payload, image.read_bytes())

    def test_ouroboros_glass_theme_uses_boot_safe_background_and_translucent_fields(self):
        theme = ROOT / "config" / "sddm" / "ouroboros-glass"
        metadata = (theme / "metadata.desktop").read_text(encoding="utf-8")
        config = (theme / "theme.conf").read_text(encoding="utf-8")
        qml = (theme / "Main.qml").read_text(encoding="utf-8")
        self.assertIn("Name=Ouroboros Glass", metadata)
        self.assertIn("ConfigFile=theme.conf", metadata)
        self.assertIn("background=/var/lib/sddm/ouroboros/background.png", config)
        self.assertIn('source: "file:///var/lib/sddm/ouroboros/background.png"', qml)
        self.assertIn('source: "file:///var/lib/sddm/ouroboros/crest.svg"', qml)
        self.assertNotIn("source: config.background", qml)
        self.assertIn("file:///var/lib/sddm/ouroboros/accent.json", qml)
        self.assertIn("property color accentColor", qml)
        self.assertIn("border.color: root.accentColor", qml)
        self.assertIn("selectionColor: root.accentColor", qml)
        self.assertIn("focusColor: root.accentColor", qml)
        self.assertIn("accentForeground", qml)
        self.assertIn('color: "#4dffffff"', qml)
        self.assertIn("echoMode: TextInput.Password", qml)
        self.assertIn("sddm.login(username.text, password.text, session.index)", qml)
        self.assertIn("import QtQuick.Controls 2.15 as QQC2", qml)
        self.assertIn("import SddmComponents 2.0 as SDDM", qml)
        self.assertIn("QQC2.TextField", qml)
        self.assertIn("QQC2.Button", qml)
        self.assertIn("SDDM.ComboBox", qml)
        self.assertIn("index: sessionModel.lastIndex", qml)
        self.assertIn('arrowIcon: Qt.resolvedUrl("arrow-down.svg")', qml)
        self.assertNotIn("\n            ComboBox {", qml)
        self.assertNotIn("\n            Button {", qml)
        arrow = theme / "arrow-down.svg"
        self.assertTrue(arrow.is_file())
        self.assertIn("<svg", arrow.read_text(encoding="utf-8"))

    def test_first_install_selects_ouroboros_glass_without_changing_authentication(self):
        config = (ROOT / "config" / "sddm" / "90-ouroboros.conf").read_text(encoding="utf-8")
        self.assertEqual(config, "[Theme]\nCurrent=ouroboros-glass\nCursorTheme=Ouroboros-Cursor\nCursorSize=30\n")
        self.assertNotIn("Autologin", config)
        self.assertNotIn("Session=", config)

    def test_polkit_actions_are_unique_and_bound_to_the_fixed_helper(self):
        policy = ROOT / "polkit" / "org.ouroboros.sddm.policy"
        root = ET.parse(policy).getroot()
        actions = root.findall("./action")
        identifiers = [action.attrib["id"] for action in actions]
        self.assertEqual(len(identifiers), len(set(identifiers)))
        self.assertEqual(set(identifiers), {"org.ouroboros.sddm.apply", "org.ouroboros.sddm.restore"})
        for action in actions:
            annotations = {
                item.attrib.get("key"): item.text
                for item in action.findall("./annotate")
            }
            self.assertEqual(
                annotations.get("org.freedesktop.policykit.exec.path"),
                "/usr/libexec/ouroboros-sddm-settings",
            )
        self.assertEqual(
            {action.findtext("./defaults/allow_active") for action in actions},
            {"auth_admin"},
        )

    def test_helper_installer_dry_run_does_not_write_system_files(self):
        import subprocess
        result = subprocess.run(
            ["bash", str(ROOT / "scripts/install/install-sddm-helper.sh"), "--dry-run"],
            check=False, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PLAN ONLY", result.stdout)
        self.assertIn("/usr/libexec/ouroboros-sddm-settings", result.stdout)
        self.assertIn("/usr/share/sddm/themes/ouroboros-glass", result.stdout)
        installer = (ROOT / "scripts" / "install" / "install-sddm-helper.sh").read_text(encoding="utf-8")
        self.assertIn('"$THEME_SOURCE/arrow-down.svg"', installer)
        self.assertIn("arrow-down.svg", installer)
        self.assertIn("/var/lib/sddm/ouroboros", result.stdout)
        self.assertIn("XCURSOR_PATH", result.stdout)
        self.assertIn("30 px", result.stdout)
        self.assertIn("Ouroboros Glass SDDM theme selection", result.stdout)
        self.assertIn("Existing SDDM Settings preferences are preserved", result.stdout)
        self.assertIn("The SDDM service was not restarted", installer)
        self.assertNotIn('echo "No SDDM configuration was changed', installer)
        self.assertIn('SDDM_CONFIG_TARGET="/etc/sddm.conf.d/90-ouroboros.conf"', installer)
        self.assertIn('if [[ -e "$SDDM_CONFIG_TARGET" ]]; then', installer)
        self.assertIn(
            'install -o root -g root -m 0644 "$SDDM_CONFIG_SOURCE" "$SDDM_CONFIG_TARGET"',
            installer,
        )

    def test_core_services_dry_run_requires_graphical_boot_for_sddm(self):
        import subprocess
        script = ROOT / "scripts" / "install" / "enable-core-services.sh"
        result = subprocess.run(
            ["bash", str(script), "--dry-run"],
            check=False, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("graphical.target", result.stdout)
        source = script.read_text(encoding="utf-8")
        self.assertIn('systemctl set-default "$DEFAULT_TARGET"', source)
        self.assertIn('systemctl get-default', source)
        self.assertIn('systemctl is-enabled --quiet sddm.service', source)

    def test_full_installer_activates_sddm_greeter_as_part_of_complete_deployment(self):
        installer = (ROOT / "install.sh").read_text(encoding="utf-8")
        self.assertNotIn("--repair-greeter", installer)
        self.assertIn('run_phase "Install restricted SDDM helper, policy and greeter theme" sudo bash "$ROOT/scripts/install/install-sddm-helper.sh" --apply', installer)
        self.assertIn('run_phase "Apply journaled package, application, Wake-on-LAN, storage and core-service stages" python "$ROOT/scripts/maintenance/project-update-transaction.py" --apply', installer)
        self.assertIn('"/etc/sddm.conf.d/90-ouroboros.conf"', installer)
        self.assertIn('[[ "$(systemctl get-default)" != "graphical.target" ]]', installer)
        self.assertIn('for unit in NetworkManager.service bluetooth.service sddm.service; do', installer)
        self.assertIn('systemctl set-default "$DEFAULT_TARGET"', (ROOT / "scripts/install/enable-core-services.sh").read_text(encoding="utf-8"))
        self.assertIn('if [[ -e "$SDDM_CONFIG_TARGET" ]]; then', (ROOT / "scripts/install/install-sddm-helper.sh").read_text(encoding="utf-8"))

    def test_sddm_installer_validates_acl_prerequisites_before_any_system_write(self):
        installer = (ROOT / "scripts/install/install-sddm-helper.sh").read_text(encoding="utf-8")
        checks = (
            'desktop_uid="${SUDO_UID:-}"',
            'command -v setfacl >/dev/null 2>&1',
            '[[ -d /var/lib/sddm && ! -L /var/lib/sddm ]]',
        )
        first_write = min(
            installer.index('cp -a -- "$THEME_TARGET" "$backup"'),
            installer.index('install -d -o root -g root -m 0755 "$THEME_TARGET"'),
            installer.index('install -D -o root -g root -m 0755 "$HELPER_SOURCE"'),
        )
        for check in checks:
            with self.subTest(check=check):
                self.assertLess(installer.index(check), first_write)
    def test_sddm_installer_refuses_symlinked_snapshot_directory_and_targets(self):
        installer = (ROOT / "scripts/install/install-sddm-helper.sh").read_text(encoding="utf-8")
        for required in (
            'SNAPSHOT_DIR="/var/lib/sddm/ouroboros"',
            '[[ ! -L "$SNAPSHOT_DIR" && -d "$SNAPSHOT_DIR" && -O "$SNAPSHOT_DIR" ]]',
            '[[ -d "$directory" && ! -L "$directory" && -O "$directory" ]]',
            '[[ ! -L "$target" && -f "$target" && -O "$target" ]]',
        ):
            self.assertIn(required, installer)
        first_write = min(
            installer.index('cp -a -- "$THEME_TARGET" "$backup"'),
            installer.index('install -d -o root -g root -m 0755 "$THEME_TARGET"'),
            installer.index('install -D -o root -g root -m 0755 "$HELPER_SOURCE" "$HELPER_TARGET"'),
        )
        self.assertLess(installer.index('[[ ! -L "$SNAPSHOT_DIR"'), first_write)
        self.assertLess(installer.index('[[ ! -L "$target"'), first_write)
    def test_privileged_helper_source_compiles(self):
        source = HELPER_PATH.read_text(encoding="utf-8")
        compile(source, str(HELPER_PATH), "exec")


if __name__ == "__main__":
    unittest.main()
