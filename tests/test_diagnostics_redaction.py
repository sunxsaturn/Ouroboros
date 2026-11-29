import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REDACTOR = ROOT / "scripts" / "maintenance" / "redact-diagnostics.py"
SPEC = importlib.util.spec_from_file_location("redact_diagnostics", REDACTOR)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
redact = MODULE.redact


class DiagnosticsRedactionTests(unittest.TestCase):
    def test_redacts_mac_ip_uuid_serial_and_private_paths(self):
        sample = (
            "mac=aa:bb:cc:dd:ee:ff ip=192.0.2.44 "
            "uuid=123e4567-e89b-12d3-a456-426614174000 "
            "Serial Number: ABC123XYZ path=/home/alice/.ssh/id_ed25519 "
            "mount=/mnt/storage/private device=/dev/disk/by-uuid/1234"
        )
        result = redact(sample)
        for secret in (
            "aa:bb:cc:dd:ee:ff", "192.0.2.44",
            "123e4567-e89b-12d3-a456-426614174000",
            "ABC123XYZ", "/home/alice", "/mnt/storage", "/dev/disk/by-uuid",
        ):
            self.assertNotIn(secret, result)
        self.assertIn("<MAC_REDACTED>", result)
        self.assertIn("<IP_REDACTED>", result)
        self.assertIn("<UUID_REDACTED>", result)
        self.assertIn("<IDENTIFIER_REDACTED>", result)
        self.assertIn("<PRIVATE_PATH>", result)
        self.assertIn("<MOUNT_PATH>", result)

    def test_redacts_ipv6_addresses_and_interface_zone_ids(self):
        sample = (
            "global=2001:db8::1234 link-local=fe80::abcd%enp8s0 "
            "mapped=::ffff:192.0.2.10\n"
        )
        result = redact(sample)
        self.assertNotIn("2001:db8::1234", result)
        self.assertNotIn("fe80::abcd", result)
        self.assertNotIn("%enp8s0", result)
        self.assertIn("<IPV6_REDACTED>", result)

    def test_redacts_alternate_identifier_labels_and_runtime_mounts(self):
        sample = (
            "serial_number=ABC123 asset-tag: ASSET-42 machine-id=deadbeef "
            "mount=/run/media/alice/USB_DISK/private\n"
        )
        result = redact(sample)
        for secret in ("ABC123", "ASSET-42", "deadbeef", "/run/media/alice"):
            self.assertNotIn(secret, result)
        self.assertEqual(result.count("<IDENTIFIER_REDACTED>"), 3)
        self.assertIn("<MOUNT_PATH>", result)

    def test_redacts_credentials_tokens_private_keys_and_url_auth(self):
        sample = (
            "Authorization: Bearer abc.def.ghi "
            "password='correct horse battery staple' api_key=sk-abcdefghijklmnopqrstuvwxyz "
            "github=ghp_abcdefghijklmnopqrstuvwxyz123456 "
            "aws=AKIA1234567890ABCDEF "
            "url=https://alice:secret@example.invalid/path\n"
            "-----BEGIN OPENSSH PRIVATE KEY-----\nprivate-material\n"
            "-----END OPENSSH PRIVATE KEY-----\n"
        )
        result = redact(sample)
        for secret in (
            "abc.def.ghi", "correct horse battery staple",
            "sk-abcdefghijklmnopqrstuvwxyz", "ghp_abcdefghijklmnopqrstuvwxyz123456",
            "AKIA1234567890ABCDEF", "alice:secret@example.invalid",
            "private-material",
        ):
            self.assertNotIn(secret, result)
        self.assertIn("<SECRET_REDACTED>", result)
        self.assertIn("<TOKEN_REDACTED>", result)
        self.assertIn("<URL_CREDENTIALS_REDACTED>", result)
        self.assertIn("<PRIVATE_KEY_REDACTED>", result)

    def test_preserves_non_sensitive_diagnostic_content(self):
        sample = "Kernel: Linux 6.12\nPipeWire: active\nHyprland: running\n"
        self.assertEqual(redact(sample), sample)


if __name__ == "__main__":
    unittest.main()
