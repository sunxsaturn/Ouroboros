import unittest
from scripts.power_menu import app
class PowerMenuTests(unittest.TestCase):
 def test_window_title_matches_launcher_name(self):
  from pathlib import Path
  source=Path(app.__file__).read_text(encoding="utf-8")
  self.assertIn('win.set_title("Power Menu")',source)
  self.assertIn('"Name=Power Menu\\n"',Path(__file__).resolve().parents[1].joinpath("scripts/install/deploy-settings.py").read_text(encoding="utf-8"))
 def test_fixed_commands(self):
  self.assertEqual(app.ACTIONS["logout"][2],("hyprctl","dispatch","exit"))
  self.assertEqual(app.ACTIONS["suspend"][2],("systemctl","suspend"))
  self.assertEqual(app.ACTIONS["reboot"][2],("systemctl","reboot"))
  self.assertEqual(app.ACTIONS["shutdown"][2],("systemctl","poweroff"))
  self.assertTrue(all(isinstance(v[2],tuple) for v in app.ACTIONS.values()))
 def test_confirmation_guards(self):
  self.assertFalse(app.ACTIONS["lock"][3])
  for key in ("logout","suspend","reboot","shutdown"):self.assertTrue(app.ACTIONS[key][3])
 def test_palette_css_validates_values(self):
  css=app.build_css({"accent":"#aa22cc","foreground":"#eeeeee"})
  self.assertIn("#aa22cc",css);self.assertIn("#eeeeee",css)
  css=app.build_css({"accent":"url(evil)","foreground":"red"})
  self.assertIn("#777777",css);self.assertIn("#f2f2f2",css);self.assertNotIn("url(evil)",css)
if __name__=="__main__":unittest.main()
