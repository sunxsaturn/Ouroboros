import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "ci" / "host_recovery_acceptance.py"
SPEC = importlib.util.spec_from_file_location("host_recovery_acceptance", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class HostRecoveryAcceptanceTests(unittest.TestCase):
    def test_reads_bounded_regular_config_without_changing_it(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "hyprland.lua"
            payload = b"return { config = true }\n"
            path.write_bytes(payload)
            before = path.stat()

            info, content = MODULE.read_config_snapshot(path)

            after = path.stat()
            self.assertEqual(content, payload)
            self.assertEqual((info.st_dev, info.st_ino), (before.st_dev, before.st_ino))
            self.assertEqual((after.st_dev, after.st_ino), (before.st_dev, before.st_ino))

    def test_rejects_symlinked_config(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "outside.lua"
            link = root / "hyprland.lua"
            target.write_text("return {}", encoding="utf-8")
            link.symlink_to(target)
            with self.assertRaisesRegex(RuntimeError, "bounded regular file"):
                MODULE.read_config_snapshot(link)

    def test_rejects_oversized_config_before_reading(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "hyprland.lua"
            with path.open("wb") as stream:
                stream.truncate(MODULE.MAX_CONFIG_BYTES + 1)
            with self.assertRaisesRegex(RuntimeError, "bounded regular file"):
                MODULE.read_config_snapshot(path)


if __name__ == "__main__":
    unittest.main()
