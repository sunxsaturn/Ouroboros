from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from control_center import system_manager as manager  # noqa: E402
from control_center import app as control_center_app  # noqa: E402


class SystemManagerBoundaryTests(unittest.TestCase):
    def test_probe_registry_contains_only_fixed_read_only_commands(self):
        self.assertTrue(manager.PROBES)
        for key, probe in manager.PROBES.items():
            with self.subTest(key=key):
                self.assertIsInstance(probe.argv, tuple)
                self.assertGreater(len(probe.argv), 1)
                self.assertNotIn("sudo", probe.argv)
                self.assertNotIn("pkexec", probe.argv)
                self.assertNotIn("sh", probe.argv)
                self.assertNotIn("-c", probe.argv)
                self.assertNotIn("--apply", probe.argv)
                self.assertNotIn("--dry-run", probe.argv)
                self.assertGreater(probe.timeout, 0)
                self.assertGreater(probe.max_output, 0)

    def test_unknown_probe_key_is_rejected_without_spawning(self):
        with mock.patch.object(manager.subprocess, "run") as run:
            with self.assertRaisesRegex(ValueError, "Unknown Control Center probe"):
                manager.run_probe("user-supplied-command")
        run.assert_not_called()

    def test_probe_uses_shell_false_bounded_timeout_and_private_environment(self):
        completed = subprocess.CompletedProcess(
            args=["systemctl", "is-active", "NetworkManager.service"],
            returncode=0,
            stdout="active\n",
            stderr="",
        )
        with mock.patch.object(manager.shutil, "which", return_value="/usr/bin/systemctl"), \
             mock.patch.object(manager.subprocess, "run", return_value=completed) as run:
            result = manager.run_probe("network_manager")
        self.assertTrue(result.available)
        self.assertEqual(result.stdout, "active\n")
        kwargs = run.call_args.kwargs
        self.assertFalse(kwargs["shell"])
        self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
        self.assertGreater(kwargs["timeout"], 0)
        self.assertEqual(kwargs["env"]["PATH"], "/usr/bin:/bin")
        self.assertNotIn("PYTHONPATH", kwargs["env"])

    def test_probe_output_limit_is_enforced(self):
        oversized = "x" * (manager.PROBES["network_manager"].max_output + 1)
        completed = subprocess.CompletedProcess(
            args=["systemctl"], returncode=0, stdout=oversized, stderr=""
        )
        with mock.patch.object(manager.shutil, "which", return_value="/usr/bin/systemctl"), \
             mock.patch.object(manager.subprocess, "run", return_value=completed):
            result = manager.run_probe("network_manager")
        self.assertFalse(result.available)
        self.assertIn("safety limit", result.message)

    def test_probe_timeout_fails_closed(self):
        with mock.patch.object(manager.shutil, "which", return_value="/usr/bin/systemctl"), \
             mock.patch.object(manager.subprocess, "run", side_effect=subprocess.TimeoutExpired("systemctl", 5)):
            result = manager.run_probe("network_manager")
        self.assertFalse(result.available)
        self.assertIn("timed out", result.message)

    def test_probe_never_accepts_user_argv(self):
        with mock.patch.object(manager.subprocess, "run") as run:
            with self.assertRaises(ValueError):
                manager.run_probe("systemctl restart NetworkManager")
        run.assert_not_called()

    def test_hyprland_monitor_parser_handles_valid_data(self):
        result = manager.ProbeResult(
            True, 0,
            '[{"name":"DP-2","width":2560,"height":1440,"refreshRate":155.0,"disabled":false}]',
        )
        item = manager._parse_monitors(result)
        self.assertEqual(item.state, "good")
        self.assertEqual(item.group, "Desktop")
        self.assertIn("DP-2", item.value)
        self.assertIn("2560×1440", item.value)
        self.assertIn("155.00 Hz", item.value)

    def test_hyprland_version_parser_uses_desktop_page(self):
        result = manager.ProbeResult(True, 0, '{"version":"Hyprland v0.54.2"}')
        item = manager._parse_hyprland_version(result)
        self.assertEqual(item.group, "Desktop")
        self.assertEqual(item.name, "Hyprland")

    def test_hyprland_monitor_parser_rejects_malformed_data(self):
        result = manager.ProbeResult(True, 0, "not json")
        item = manager._parse_monitors(result)
        self.assertEqual(item.state, "unknown")
        self.assertEqual(item.value, "Unknown")

    def test_restore_status_does_not_expose_journal_path(self):
        result = manager.ProbeResult(
            True, 0,
            "Pending restore journal: valid\nVerified snapshot: /home/sun/private/backups/snapshot-secret\n",
        )
        item = manager._recovery_item(result)
        self.assertEqual(item.state, "warning")
        self.assertNotIn("/home/", item.detail)
        self.assertNotIn("snapshot-secret", item.detail)

    def test_status_collection_refuses_root(self):
        with mock.patch.object(manager.os, "geteuid", return_value=0):
            with self.assertRaisesRegex(manager.ReadOnlyError, "never with sudo"):
                manager.collect_snapshot()

    def test_control_center_dry_run_does_not_import_gtk_or_run_probes(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts/control_center/app.py"), "--dry-run"],
            check=False,
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PLAN ONLY", result.stdout)
        self.assertNotIn("gi.repository", result.stdout + result.stderr)

    def test_manager_page_and_app_expose_no_privileged_action(self):
        app = (ROOT / "scripts/control_center/app.py").read_text(encoding="utf-8")
        self.assertNotIn("pkexec", app)
        self.assertNotIn("sudo ", app)
        self.assertIn("Read-only mode", app)
        for forbidden in ("yellow", "orange", "brown"):
            self.assertNotIn(forbidden, app.lower())
        self.assertIn("package installation, upgrades, service changes", app)


    def test_status_cards_use_responsive_non_selectable_flow_layout(self):
        class Widget:
            def __init__(self, **kwargs):
                self.kwargs = kwargs
                self.children = []
                self.classes = set()

            def add_css_class(self, value):
                self.classes.add(value)

            def append(self, child):
                self.children.append(child)

            def set_selectable(self, value):
                self.selectable = value

        class FlowBox(Widget):
            def set_selection_mode(self, value):
                self.selection_mode = value

            def set_homogeneous(self, value):
                self.homogeneous = value

            def set_min_children_per_line(self, value):
                self.minimum = value

            def set_max_children_per_line(self, value):
                self.maximum = value

            def set_row_spacing(self, value):
                self.row_spacing = value

            def set_column_spacing(self, value):
                self.column_spacing = value

        class FakeGtk:
            class Orientation:
                VERTICAL = "vertical"

            class SelectionMode:
                NONE = "none"

        FakeGtk.Box = Widget
        FakeGtk.Label = Widget
        FakeGtk.FlowBox = FlowBox

        item = manager.StatusItem("Desktop", "Hyprland", "Running", "Read-only status.", "good")
        page = control_center_app._page(FakeGtk, "Desktop", "Display status.", (item,))
        flow = next(child for child in page.children if isinstance(child, FlowBox))
        self.assertEqual(flow.minimum, 1)
        self.assertEqual(flow.maximum, 2)
        self.assertTrue(flow.homogeneous)
        self.assertEqual(flow.selection_mode, FakeGtk.SelectionMode.NONE)
        self.assertEqual(len(flow.children), 1)
        self.assertTrue(flow.children[0].children[1].selectable)

    def test_refresh_preserves_selected_navigation_page(self):
        class Page:
            def __init__(self):
                self.children = []

            def append(self, child):
                self.children.append(child)

        class Label:
            def __init__(self, **kwargs):
                self.kwargs = kwargs

            def add_css_class(self, value):
                pass

        class FakeGtk:
            pass

        FakeGtk.Label = Label

        class Stack:
            def __init__(self):
                self.visible = "hardware"
                self.children = {}

            def get_visible_child_name(self):
                return self.visible

            def remove(self, page):
                for name, value in tuple(self.children.items()):
                    if value is page:
                        del self.children[name]

            def add_titled(self, page, name, title):
                self.children[name] = page

            def set_visible_child_name(self, name):
                self.visible = name

        application = object.__new__(control_center_app.ControlCenterApplication)
        application.Gtk = FakeGtk
        application.snapshot = manager.StatusSnapshot(())
        application.stack = Stack()
        application.pages = {page_id: Page() for page_id, *_ in control_center_app.PAGES}
        application.stack.children = dict(application.pages)
        refreshed = manager.StatusSnapshot((
            manager.StatusItem("Hardware", "Audio graph", "Available", "Read-only query.", "good"),
        ))
        with mock.patch.object(control_center_app, "collect_snapshot", return_value=refreshed), \
             mock.patch.object(control_center_app, "_page", side_effect=lambda *_args: Page()):
            application._refresh(None)
        self.assertEqual(application.stack.visible, "hardware")
        self.assertEqual(application.snapshot, refreshed)
        self.assertEqual(set(application.pages), {page_id for page_id, *_ in control_center_app.PAGES})

    def test_quick_start_page_renders_the_six_offline_onboarding_cards(self):
        class Widget:
            def __init__(self, **kwargs):
                self.kwargs = kwargs
                self.children = []
                self.classes = set()

            def add_css_class(self, value):
                self.classes.add(value)

            def append(self, child):
                self.children.append(child)

            def set_selectable(self, value):
                self.selectable = value

        class FlowBox(Widget):
            def set_selection_mode(self, value): self.selection_mode = value
            def set_homogeneous(self, value): self.homogeneous = value
            def set_min_children_per_line(self, value): self.minimum = value
            def set_max_children_per_line(self, value): self.maximum = value
            def set_row_spacing(self, value): self.row_spacing = value
            def set_column_spacing(self, value): self.column_spacing = value

        class FakeGtk:
            class Orientation: VERTICAL = 'vertical'
            class SelectionMode: NONE = 'none'

        FakeGtk.Box = Widget
        FakeGtk.Label = Widget
        FakeGtk.FlowBox = FlowBox
        application = object.__new__(control_center_app.ControlCenterApplication)
        application.Gtk = FakeGtk
        application.snapshot = manager.StatusSnapshot(())
        page = application._build_page('quick-start', 'Quick Start', 'Guide.', 'Quick Start')
        cards = next(child for child in page.children if isinstance(child, FlowBox))
        self.assertEqual(len(cards.children), 6)
        values = [card.children[1].kwargs['label'] for card in cards.children]
        self.assertEqual(values, ['Settings', 'Wallpapers', 'Settings → Keybindings', 'Hyprshot', 'Read-only Control Center', 'Hyprland configuration only'])
        details = [card.children[2].kwargs['label'] for card in cards.children]
        self.assertTrue(any('15 minutes' in detail for detail in details))
        self.assertTrue(any('preview-only' in detail for detail in details))
        self.assertIn('Ctrl+1–6', (ROOT / 'scripts/control_center/app.py').read_text(encoding='utf-8'))
    def test_user_deployment_installs_versioned_app_and_menu_entry(self):
        deploy_path = ROOT / "scripts" / "install" / "deploy-control-center.py"
        spec = importlib.util.spec_from_file_location("control_center_deploy_test", deploy_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with __import__("tempfile").TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            source = Path(temporary) / "source"
            home.mkdir()
            for relative in module.SOURCE_FILES:
                target = source / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("test payload: " + relative, encoding="utf-8")
            menu = module.deploy(source, home)
            self.assertTrue(menu.is_file())
            entry = menu.read_text(encoding="utf-8")
            self.assertIn("Name=Control Center", entry)
            self.assertNotIn("Name=Arch Hyprland", entry)
            app_source = (ROOT / "scripts" / "control_center" / "app.py").read_text(encoding="utf-8")
            self.assertIn('self.window.set_title("Control Center")', app_source)
            self.assertIn('title = Gtk.Label(label="Control Center")', app_source)
            current = home / module.INSTALL_RELATIVE / "current"
            self.assertTrue(current.is_symlink())
            self.assertTrue((current / "scripts/control_center/app.py").is_file())
            self.assertTrue((current / "scripts/maintenance/backup-recovery.py").is_file())
            entry = menu.read_text(encoding="utf-8")
            self.assertIn(str(current / "scripts/control_center/app.py"), entry)
            self.assertIn("Terminal=false", entry)
            self.assertNotIn("sudo", entry.lower())

    def test_user_deployment_honors_custom_xdg_data_home(self):
        deploy_path = ROOT / "scripts" / "install" / "deploy-control-center.py"
        spec = importlib.util.spec_from_file_location("control_center_xdg_data_test", deploy_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with __import__("tempfile").TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            data_home = home / "custom-data"
            home.mkdir()
            with mock.patch.dict(os.environ, {"XDG_DATA_HOME": str(data_home)}):
                menu = module.deploy(ROOT, home)
            self.assertEqual(menu, data_home / "applications/org.archhyprland.ControlCenter.desktop")
            self.assertTrue(menu.is_file())
            self.assertFalse((home / ".local/share/applications/org.archhyprland.ControlCenter.desktop").exists())

    def test_user_deployment_refuses_symlinked_install_path(self):
        deploy_path = ROOT / "scripts" / "install" / "deploy-control-center.py"
        spec = importlib.util.spec_from_file_location("control_center_deploy_symlink_test", deploy_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with __import__("tempfile").TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            outside = Path(temporary) / "outside"
            home.mkdir()
            outside.mkdir()
            (home / ".local").symlink_to(outside, target_is_directory=True)
            with self.assertRaisesRegex(module.DeploymentError, "symlink"):
                module.deploy(ROOT, home)


if __name__ == "__main__":
    unittest.main()
