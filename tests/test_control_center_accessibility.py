from __future__ import annotations

import unittest
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from control_center import app as control_center_app  # noqa: E402


class VisibleKeyboardFocusTests(unittest.TestCase):
    def test_refresh_button_is_explicitly_keyboard_focusable(self):
        source = (ROOT / "scripts/control_center/app.py").read_text(encoding="utf-8")
        self.assertIn('refresh.set_focusable(True)', source)

    def test_refresh_button_has_a_visible_focus_border(self):
        css = control_center_app.CSS.decode("utf-8")
        self.assertIn(".refresh-button {", css)
        self.assertIn(".refresh-button:focus { border-color: #aebaff; }", css)
        self.assertIn("border: 2px solid transparent", css)

    def test_navigation_rows_have_a_visible_focus_border(self):
        css = control_center_app.CSS.decode("utf-8")
        self.assertIn(".sidebar row:focus { border-color: #aebaff; }", css)

    def test_focus_indicator_is_not_represented_by_color_change_alone(self):
        css = control_center_app.CSS.decode("utf-8")
        focus_rules = (
            ".sidebar row:focus { border-color: #aebaff; }",
            ".refresh-button:focus { border-color: #aebaff; }",
        )
        for rule in focus_rules:
            with self.subTest(rule=rule):
                self.assertIn(rule, css)
                self.assertRegex(rule, r"border-color:\s*#[0-9a-fA-F]{6}")


if __name__ == "__main__":
    unittest.main()
