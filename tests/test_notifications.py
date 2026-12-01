from pathlib import Path
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from settings import appearance,notifications  # noqa: E402

class NotificationSettingsTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.home=Path(self.temp.name)/"home"; self.home.mkdir()
        self.config=self.home/".config"
        self.env=patch.dict(os.environ,{"HOME":str(self.home),"XDG_CONFIG_HOME":str(self.config),
                                       "XDG_STATE_HOME":str(self.home/".local/state")})
        self.env.start(); self.addCleanup(self.env.stop)
    def tearDown(self): self.temp.cleanup()
    def palette(self):
        return appearance._wallpaper_palette_for_mode({"schema":1,"accent":"#285ec7","secondary":"#7556b5"},"dark")
    def test_defaults_and_bounded_ranges(self):
        defaults=notifications.default_preferences()
        self.assertEqual(defaults["corner_radius"],14)
        self.assertEqual(defaults["background_opacity"],0.90)
        self.assertEqual(notifications.normalize_preferences(defaults),defaults)
        for key,value in (("corner_radius",25),("border_width",-1),("padding",3),("font_size",9),
                          ("spacing",17),("background_opacity",.83),("background_opacity",1.1)):
            with self.subTest(key=key,value=value),self.assertRaises(notifications.NotificationSettingsError):
                notifications.normalize_preferences(dict(defaults,**{key:value}))
        with self.assertRaises(notifications.NotificationSettingsError):
            notifications.normalize_preferences(dict(defaults,shell_command="touch /tmp/no"))
    def test_missing_wallpaper_palette_uses_neutral_grayscale_not_a_fixed_hue(self):
        with patch.object(notifications.appearance, "get_effective_palette_mode", return_value="dark"), \
             patch.object(notifications.appearance, "_load_wallpaper_palette", return_value=None):
            palette = notifications._current_palette()
        self.assertTrue(palette["fallback_used"])
        for field in ("accent", "secondary"):
            channels = [int(palette[field][index:index + 2], 16) for index in (1, 3, 5)]
            self.assertLessEqual(max(channels) - min(channels), 5)

    def test_generated_css_uses_dynamic_palette_and_selected_style_values(self):
        prefs=dict(notifications.default_preferences(),corner_radius=20,border_width=2,padding=16,
                   font_size=15,spacing=10,background_opacity=.85)
        css=notifications.render_css(prefs,self.palette())
        self.assertIn("border-radius: 20px",css)
        self.assertIn("border: 2px solid",css)
        self.assertIn("padding: 16px",css)
        self.assertIn("font-size: 15px",css)
        self.assertIn("rgba(",css)
        self.assertIn("#285ec7",css)
        self.assertNotIn("yellow",css.lower())
        self.assertNotIn("orange",css.lower())
        self.assertNotIn("brown",css.lower())
    def test_apply_preserves_user_css_and_stores_private_preferences(self):
        style=self.config/"swaync/style.css"; style.parent.mkdir(parents=True)
        style.write_text("/* user rule */\n.custom-widget { margin: 2px; }\n",encoding="utf-8")
        state={"schema":2,"files":{"swaync":{"exists":True,"content":"","mode":0o600,"last_written_sha256":""}}}
        with patch.object(notifications,"_current_palette",return_value=self.palette()), \
             patch.object(appearance,"_schema_keys",return_value={"color-scheme"}), \
             patch.object(appearance,"_ensure_state",return_value=state), \
             patch.object(appearance,"_reload_swaync",return_value=True):
            result=notifications.apply_settings(dict(notifications.default_preferences(),corner_radius=18))
        content=style.read_text(encoding="utf-8")
        self.assertIn("/* user rule */",content)
        self.assertIn(".custom-widget { margin: 2px; }",content)
        self.assertIn("border-radius: 18px",content)
        saved_path=notifications._preferences_path()
        saved=json.loads(saved_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["corner_radius"],18)
        self.assertEqual(saved_path.stat().st_mode&0o777,0o600)
        self.assertTrue(result["reloaded"])
    def test_failed_css_write_restores_existing_user_css(self):
        style=self.config/"swaync/style.css"; style.parent.mkdir(parents=True)
        original="/* original */\n.notification { padding: 2px; }\n"
        style.write_text(original,encoding="utf-8")
        state={"schema":2,"files":{"swaync":{"exists":True,"content":"","mode":0o600,"last_written_sha256":""}}}
        with patch.object(notifications,"_current_palette",return_value=self.palette()), \
             patch.object(appearance,"_schema_keys",return_value={"color-scheme"}), \
             patch.object(appearance,"_ensure_state",return_value=state), \
             patch.object(appearance,"_managed_css",side_effect=appearance.AppearanceError("simulated publication failure")):
            with self.assertRaises(notifications.NotificationSettingsError):
                notifications.apply_settings(notifications.default_preferences())
        self.assertEqual(style.read_text(encoding="utf-8"),original)
        self.assertFalse(notifications._preferences_path().exists())

if __name__=="__main__": unittest.main()
