from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "settings"))
import monitor_auto  # noqa: E402


class MonitorAutoSelectionTests(unittest.TestCase):
    def test_highest_resolution_outranks_a_faster_lower_resolution(self):
        modes = [
            "1920x1080@240.00Hz",
            "2560x1440@60.00Hz",
            "2560x1440@155.00Hz",
            "1920x1080@60.00Hz",
        ]
        self.assertEqual(monitor_auto.select_best_mode(modes), "2560x1440@155")

    def test_highest_refresh_wins_when_resolution_is_equal(self):
        modes = ["2560x1440@59.951Hz", "2560x1440@120Hz", "2560x1440@155.00Hz"]
        self.assertEqual(monitor_auto.select_best_mode(modes), "2560x1440@155")

    def test_higher_pixel_area_is_the_primary_resolution_order(self):
        modes = ["3840x1080@144Hz", "2560x1600@60Hz"]
        self.assertEqual(monitor_auto.select_best_mode(modes), "3840x1080@144")

    def test_invalid_or_malformed_modes_are_ignored(self):
        modes = ["preferred", "999999x1440@155Hz", "1920x1080@0Hz", "2560x1440@155Hz"]
        self.assertEqual(monitor_auto.select_best_mode(modes), "2560x1440@155")

    def test_empty_mode_list_has_no_selection(self):
        self.assertIsNone(monitor_auto.select_best_mode([]))
        self.assertIsNone(monitor_auto.select_best_mode("2560x1440@155"))

    def test_runtime_mode_change_uses_existing_numeric_layout_position(self):
        monitor = {
            "name": "DP-1",
            "disabled": False,
            "width": 2560,
            "height": 1440,
            "refreshRate": 59.951,
            "availableModes": ["2560x1440@59.951Hz", "2560x1440@155.00Hz"],
            "x": 0,
            "y": 0,
            "scale": 1.0,
        }
        with (
            __import__("unittest").mock.patch.object(
                monitor_auto, "load_studio_monitor_profiles", return_value={}
            ),
            __import__("unittest").mock.patch.object(
                monitor_auto, "monitor_inventory", return_value=[monitor]
            ),
            __import__("unittest").mock.patch.object(
                monitor_auto, "_wait_for_mode", return_value=True
            ),
            __import__("unittest").mock.patch.object(monitor_auto, "_hyprctl") as hyprctl,
        ):
            self.assertEqual(monitor_auto.select_modes(), 0)
        hyprctl.assert_called_once_with([
            "keyword", "monitor", "DP-1,2560x1440@155,0x0,1.00"
        ])

    def test_saved_studio_profiles_are_preserved(self):
        state = {
            "schema": 3,
            "monitors": [
                {"output": "DP-1", "mode": "1920x1080@60", "position": "auto", "scale": 1.0}
            ],
        }
        self.assertEqual(monitor_auto.studio_monitor_outputs(state), {"DP-1"})

    def test_legacy_studio_state_without_monitor_profiles_is_supported(self):
        state = {"schema": 1, "layout": "dwindle"}
        self.assertEqual(monitor_auto.studio_monitor_outputs(state), set())

    def test_corrupt_or_unsafe_studio_profiles_are_rejected(self):
        invalid_states = (
            None,
            [],
            {"schema": 9, "monitors": []},
            {"schema": 3, "monitors": "DP-1"},
            {"schema": 3, "monitors": [{"output": "DP-1;exec bad"}]},
            {"schema": 3, "monitors": [{"output": "DP-1"}, {"output": "DP-1"}]},
        )
        for state in invalid_states:
            with self.subTest(state=state):
                with self.assertRaises(monitor_auto.MonitorAutoError):
                    monitor_auto.studio_monitor_outputs(state)


if __name__ == "__main__":
    unittest.main()
