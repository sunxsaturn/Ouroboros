from __future__ import annotations

from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from control_center import app as control_center_app  # noqa: E402


class FakeAction:
    def __init__(self, name):
        self.name = name
        self.callback = None

    def connect(self, signal, callback):
        if signal != "activate":
            raise AssertionError(f"Unexpected signal: {signal}")
        self.callback = callback

    def activate(self):
        if self.callback is None:
            raise AssertionError("Action has no activation callback")
        self.callback(self, None)


class FakeApplication:
    def __init__(self):
        self.actions = {}
        self.accelerators = {}

    def add_action(self, action):
        if action.name in self.actions:
            raise AssertionError(f"Duplicate action: {action.name}")
        self.actions[action.name] = action

    def set_accels_for_action(self, detailed_action_name, accelerators):
        self.accelerators[detailed_action_name] = tuple(accelerators)


class FakeStack:
    def __init__(self):
        self.visible_page = None

    def set_visible_child_name(self, page_id):
        self.visible_page = page_id


class FakeGio:
    class SimpleAction:
        @staticmethod
        def new(name, parameter_type):
            if parameter_type is not None:
                raise AssertionError("Control Center actions must not accept parameters")
            return FakeAction(name)


class KeyboardShortcutTests(unittest.TestCase):
    def setUp(self):
        self.application = object.__new__(control_center_app.ControlCenterApplication)
        self.application.Gio = FakeGio
        self.application.application = FakeApplication()
        self.application.stack = FakeStack()
        self.application.pages = {
            page_id: object() for page_id, *_ in control_center_app.PAGES
        }
        self.application._refresh = mock.Mock()

    def test_fixed_actions_have_one_refresh_and_six_page_shortcuts(self):
        self.application._install_keyboard_actions()

        expected = {
            "app.refresh-status": ("<Primary>r",),
            "app.show-overview": ("<Primary>1",),
            "app.show-quick-start": ("<Primary>2",),
            "app.show-desktop": ("<Primary>3",),
            "app.show-hardware": ("<Primary>4",),
            "app.show-manager": ("<Primary>5",),
            "app.show-recovery": ("<Primary>6",),
        }
        self.assertEqual(self.application.application.accelerators, expected)
        self.assertEqual(
            set(self.application.application.actions),
            {name.removeprefix("app.") for name in expected},
        )

    def test_page_shortcut_changes_only_to_its_fixed_page(self):
        self.application._install_keyboard_actions()

        self.application.application.actions["show-hardware"].activate()
        self.assertEqual(self.application.stack.visible_page, "hardware")

        self.application.application.actions["show-recovery"].activate()
        self.assertEqual(self.application.stack.visible_page, "recovery")

    def test_refresh_shortcut_reuses_read_only_refresh_path(self):
        self.application._install_keyboard_actions()

        self.application.application.actions["refresh-status"].activate()

        self.application._refresh.assert_called_once_with(None)

    def test_page_shortcut_is_safe_before_window_or_for_unknown_page(self):
        self.application.stack = None
        self.application._page_action("overview")(None, None)

        self.application.stack = FakeStack()
        self.application._page_action("not-a-page")(None, None)

        self.assertIsNone(self.application.stack.visible_page)


if __name__ == "__main__":
    unittest.main()
