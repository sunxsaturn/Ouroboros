import subprocess
import unittest
from unittest.mock import patch

from scripts.settings import network


class NetworkSettingsTests(unittest.TestCase):
    def test_wifi_state_requires_verified_boolean(self):
        with patch.object(network, "_nmcli", return_value="enabled\n"):
            self.assertTrue(network.wifi_enabled())
        with patch.object(network, "_nmcli", return_value="disabled\n"):
            self.assertFalse(network.wifi_enabled())
        with patch.object(network, "_nmcli", return_value="unknown\n"):
            with self.assertRaises(network.NetworkControlError):
                network.wifi_enabled()

    def test_nmcli_escaped_fields_are_parsed_without_splitting_ssid_colons(self):
        self.assertEqual(network._split_row(r"wifi\\:home:uuid:type:device"), ["wifi:home", "uuid", "type", "device"])

    def test_saved_connection_activation_requires_uuid(self):
        with self.assertRaises(network.NetworkControlError):
            network.activate_connection("not-a-uuid")
        with self.assertRaises(network.NetworkControlError):
            network.deactivate_connection("not-a-uuid")

    def test_connection_properties_read_network_name_speed_ipv6_and_duplex(self):
        output = "Home Wi-Fi\n802-11-wireless\nHome SSID\n\n\n\nauto\n"
        with patch.object(network, "_nmcli", return_value=output) as run:
            values = network.connection_properties("12345678-1234-1234-1234-123456789abc")
        self.assertEqual(values["name"], "Home Wi-Fi")
        self.assertEqual(values["ssid"], "Home SSID")
        self.assertEqual(values["type"], "802-11-wireless")
        self.assertEqual(values["ipv6_method"], "auto")
        self.assertIn("--get-values", run.call_args.args[0])

    def test_update_wifi_name_and_ipv6_use_uuid_and_verify(self):
        before = "Home Wi-Fi\n802-11-wireless\nHome SSID\n\n\n\nauto\n"
        after = "Guest Wi-Fi\n802-11-wireless\nGuest Wi-Fi\n\n\n\ndisabled\n"
        with patch.object(network, "_nmcli", side_effect=[before, "", after]) as run:
            values = network.update_connection(
                "12345678-1234-1234-1234-123456789abc",
                name="Guest Wi-Fi", ipv6_method="disabled",
            )
        self.assertEqual(values["ssid"], "Guest Wi-Fi")
        modify = run.call_args_list[1].args[0]
        self.assertEqual(modify[:4], ["connection", "modify", "uuid", "12345678-1234-1234-1234-123456789abc"])
        self.assertIn("802-11-wireless.ssid", modify)
        self.assertIn("ipv6.method", modify)

    def test_ethernet_speed_negotiation_speed_and_duplex_are_profile_scoped(self):
        before = "Wired\n802-3-ethernet\n\n\nyes\n\n\nauto\n"
        after = "Wired\n802-3-ethernet\n\n\nno\n1000\nfull\nauto\n"
        with patch.object(network, "_nmcli", side_effect=[before, "", after]) as run:
            values = network.update_connection(
                "12345678-1234-1234-1234-123456789abc",
                auto_negotiate=False, speed=1000, duplex="full",
            )
        self.assertEqual(values["auto_negotiate"], "no")
        modify = run.call_args_list[1].args[0]
        self.assertIn("802-3-ethernet.auto-negotiate", modify)
        self.assertIn("802-3-ethernet.speed", modify)
        self.assertIn("802-3-ethernet.duplex", modify)

    def test_invalid_network_profile_values_are_rejected_before_nmcli(self):
        before = "Wired\n802-3-ethernet\n\n\nyes\n\n\nauto\n"
        with patch.object(network, "_nmcli", return_value=before) as run:
            with self.assertRaises(network.NetworkControlError):
                network.update_connection(
                    "12345678-1234-1234-1234-123456789abc",
                    ipv6_method="arbitrary-command",
                )
            with self.assertRaises(network.NetworkControlError):
                network.update_connection(
                    "12345678-1234-1234-1234-123456789abc",
                    auto_negotiate=False, speed=666, duplex="full",
                )
        run.assert_called()

    def test_network_name_rejects_control_characters(self):
        before = "Office\n802-11-wireless\nOffice\n\n\n\nauto\n"
        with patch.object(network, "_nmcli", return_value=before) as run:
            with self.assertRaises(network.NetworkControlError):
                network.update_connection(
                    "12345678-1234-1234-1234-123456789abc",
                    name="Office\nmalicious",
                )
        run.assert_called_once()

    def test_full_networkmanager_editor_uses_safe_terminal_arguments(self):
        with patch.object(network.shutil, "which", side_effect=["/usr/bin/kitty", "/usr/bin/nmcli"]), \
             patch.object(network.subprocess, "Popen") as popen:
            message = network.open_connection_editor("12345678-1234-1234-1234-123456789abc")
        self.assertIn("full connection editor", message)
        argv = popen.call_args.args[0]
        self.assertEqual(argv[-4:], ["connection", "edit", "uuid", "12345678-1234-1234-1234-123456789abc"])
        self.assertFalse(popen.call_args.kwargs["shell"])


if __name__ == "__main__":
    unittest.main()
