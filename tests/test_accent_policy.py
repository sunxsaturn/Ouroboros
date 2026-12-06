from __future__ import annotations

import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import accent_policy


class AccentPolicyTests(unittest.TestCase):
    def test_allowed_chromatic_families_and_neutrals(self):
        accepted = {
            "#d52b20": "red",
            "#279b55": "green",
            "#20aeb5": "cyan",
            "#2864c7": "blue",
            "#7046bb": "purple",
            "#8b3be0": "purple",
            "#d52b55": "red",
            "#a0a0a0": "neutral",
            "#f5f5f5": "neutral",
            "#171717": "neutral",
        }
        for color, family in accepted.items():
            with self.subTest(color=color):
                self.assertEqual(accent_policy.family_for_rgb(accent_policy.parse_hex(color)), family)
                self.assertEqual(accent_policy.validate_hex(color), color.upper())

    def test_excluded_yellow_orange_brown_and_pink_are_rejected(self):
        excluded = ("#e0d321", "#e87a22", "#8b4513", "#d9349b", "#ec4caa")
        for color in excluded:
            with self.subTest(color=color):
                with self.assertRaises(accent_policy.AccentColorError):
                    accent_policy.validate_hex(color)

    def test_hue_boundaries_do_not_reintroduce_excluded_ranges(self):
        self.assertEqual(accent_policy.hue_family(0), "red")
        self.assertEqual(accent_policy.hue_family(14.999), "red")
        self.assertIsNone(accent_policy.hue_family(15))
        self.assertIsNone(accent_policy.hue_family(74.999))
        self.assertEqual(accent_policy.hue_family(75), "green")
        self.assertEqual(accent_policy.hue_family(165), "cyan")
        self.assertEqual(accent_policy.hue_family(195), "blue")
        self.assertEqual(accent_policy.hue_family(255), "purple")
        self.assertEqual(accent_policy.hue_family(285), "purple")
        self.assertEqual(accent_policy.hue_family(299.999), "purple")
        self.assertIsNone(accent_policy.hue_family(300))
        self.assertIsNone(accent_policy.hue_family(344.999))
        self.assertEqual(accent_policy.hue_family(345), "red")
        self.assertEqual(accent_policy.hue_family(359.999), "red")
        self.assertIsNone(accent_policy.hue_family(360))
        self.assertIsNone(accent_policy.hue_family(-0.1))
        self.assertIsNone(accent_policy.hue_family(True))

    def test_rgb_serialization_rejects_bool_and_out_of_range_channels(self):
        self.assertEqual(accent_policy.rgb_to_hex((1, 127, 255)), "#017fff")
        for rgb in ((True, 1, 2), (-1, 1, 2), (1, 2, 256), (1, 2)):
            with self.subTest(rgb=rgb):
                with self.assertRaises(accent_policy.AccentColorError):
                    accent_policy.rgb_to_hex(rgb)


if __name__ == "__main__":
    unittest.main()
