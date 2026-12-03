from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from settings import network  # noqa: E402


class NetworkSettingsTests(unittest.TestCase):
    def test_nmcli_escaped_fields_are_parsed_without_splitting_ssid_colons(self):
        self.assertEqual(
            network._split_row(r"Home\sWiFi:12345678-1234-1234-1234-123456789abc:802-11-wireless:wlan0"),
            ["Home WiFi", "12345678-1234-1234-1234-123456789abc", "802-11-wireless", "wlan0"],
        )
        self.assertEqual(network._split_row(r"Office\:Guest:in-use"), ["Office:Guest", "in-use"])

    def test_saved_connection_activation_requires_a_valid_uuid(self):
        with self.assertRaises(network.NetworkControlError):
            network.activate_connection("not-a-uuid")
        with self.assertRaises(network.NetworkControlError):
            network.deactivate_connection("../../etc/passwd")

    def test_saved_connection_activation_uses_uuid_not_profile_name(self):
        uuid = "12345678-1234-1234-1234-123456789abc"
        with patch.object(network, "_nmcli", return_value="activated") as run:
            self.assertEqual(network.activate_connection(uuid), "activated")
        run.assert_called_once_with(["connection", "up", "uuid", uuid])

    def test_wifi_toggle_is_verified_after_the_change(self):
        with patch.object(network, "_nmcli", return_value="") as run:
            with patch.object(network, "wifi_enabled", return_value=True):
                self.assertEqual(network.set_wifi_enabled(True), "Wi-Fi enabled.")
        self.assertEqual(run.call_count, 1)
        self.assertEqual(run.call_args.args[0], ["radio", "wifi", "on"])

    def test_invalid_wifi_state_is_rejected(self):
        with self.assertRaises(network.NetworkControlError):
            network.set_wifi_enabled("yes")


if __name__ == "__main__":
    unittest.main()
