from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "install" / "mount-data-disks.sh"
UUID = "11111111-2222-4333-8444-555555555555"


class StorageMountManifestTests(unittest.TestCase):
    def run_manifest(self, row: str) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as temporary:
            manifest = Path(temporary) / "storage-mounts.tsv"
            manifest.write_text(row, encoding="utf-8")
            environment = {**os.environ, "OUROBOROS_STORAGE_MANIFEST": str(manifest)}
            return subprocess.run(
                ["bash", str(SCRIPT), "--dry-run"],
                capture_output=True, text=True, check=False, timeout=10, env=environment,
            )

    def test_valid_local_mount_options_pass_plan_only_preflight(self):
        result = self.run_manifest(
            f"{UUID}\t/mnt/data-disk\text4\tdefaults,noatime,nofail,x-systemd.device-timeout=10s\n"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PLAN ONLY", result.stdout)
        self.assertIn("Would configure one explicitly allowlisted data mount", result.stdout)

    def test_only_supported_kernel_filesystems_are_allowed(self):
        for filesystem in ("fuse.sshfs", "ntfs", "ntfs-3g", "overlay", "ext4;touch"):
            with self.subTest(filesystem=filesystem):
                result = self.run_manifest(
                    f"{UUID}\t/mnt/data-disk\t{filesystem}\tdefaults,nofail\n"
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("filesystem type", result.stderr)

    def test_mount_options_match_the_selected_filesystem(self):
        accepted = (
            ("ext4", "defaults,noatime,nofail,x-systemd.device-timeout=10s"),
            ("vfat", "defaults,uid=1000,gid=1000,umask=0022,shortname=winnt,utf8,flush"),
            ("exfat", "defaults,uid=1000,gid=1000,umask=0022"),
            ("ntfs3", "defaults,uid=1000,gid=1000,umask=0022,windows_names"),
            ("btrfs", "defaults,subvol=@,subvolid=5,compress=zstd"),
            ("ext4", "defaults,ro,nodev,nosuid,noexec"),
        )
        for filesystem, options in accepted:
            with self.subTest(filesystem=filesystem, options=options):
                result = self.run_manifest(
                    f"{UUID}\\t/mnt/data-disk\\t{filesystem}\\t{options}\\n"
                )
                self.assertEqual(result.returncode, 0, result.stderr)
        rejected = (
            ("ext4", "defaults,uid=1000"),
            ("ext4", "defaults,subvol=@"),
            ("vfat", "defaults,compress=zstd"),
            ("vfat", "defaults,subvolid=5"),
            ("ntfs3", "defaults,shortname=winnt"),
            ("ext4", "defaults,windows_names"),
            ("ext4", "defaults,x-systemdXdevice-timeout=10s"),
            ("ext4", "defaults,ro,rw"),
            ("ext4", "defaults,sync,async"),
            ("ext4", "defaults,discard,nodiscard"),
            ("ext4", "defaults,noatime,relatime"),
        )
        for filesystem, options in rejected:
            with self.subTest(filesystem=filesystem, options=options):
                result = self.run_manifest(
                    f"{UUID}\\t/mnt/data-disk\\t{filesystem}\\t{options}\\n"
                )
                self.assertNotEqual(result.returncode, 0)

    def test_invalid_filesystem_type_delimiters_are_rejected(self):
        for filesystem in ("ext4 other", "ext4#comment", "ext4;touch", "ext4/evil", "x" * 33):
            with self.subTest(filesystem=filesystem):
                result = self.run_manifest(
                    f"{UUID}\t/mnt/data-disk\t{filesystem}\tdefaults,nofail\n"
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("filesystem type", result.stderr)

    def test_unsafe_mount_option_whitespace_and_delimiters_are_rejected(self):
        for options in (
            "defaults nofail",
            "defaults\tuid=1000",
            "defaults#comment",
            "defaults;touch",
            "defaults\\\\nuid=1000",
            "defaults,/tmp/file",
            "defaults," + "x" * 250,
            ",".join(["defaults"] * 33),
        ):
            with self.subTest(options=options):
                result = self.run_manifest(
                    f"{UUID}\t/mnt/data-disk\text4\t{options}\n"
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("mount-option syntax", result.stderr)

    def test_manifest_remains_plan_only_and_does_not_print_private_identifiers(self):
        result = self.run_manifest(
            f"{UUID}\t/mnt/private-data\text4\tdefaults,nofail\n"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(UUID, result.stdout)
        self.assertNotIn("/mnt/private-data", result.stdout)
        self.assertIn("no directories, filesystems, or mount configuration will be changed.", result.stdout)


if __name__ == "__main__":
    unittest.main()