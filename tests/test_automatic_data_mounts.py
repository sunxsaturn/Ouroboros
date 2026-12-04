from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "install" / "discover-data-disks.py"
SPEC = importlib.util.spec_from_file_location("discover_data_disks", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def sample_inventory():
    return {
        "blockdevices": [
            {
                "name": "/dev/nvme0n1",
                "type": "disk",
                "children": [
                    {"name": "/dev/nvme0n1p1", "type": "part", "fstype": "vfat",
                     "label": "EFI", "uuid": "A1B2-C3D4", "mountpoints": ["/boot"], "ro": "0"},
                    {"name": "/dev/nvme0n1p2", "type": "part", "fstype": "ext4",
                     "label": "ROOT", "uuid": "11111111-2222-4333-8444-555555555555",
                     "mountpoints": ["/"], "ro": "0"},
                    {"name": "/dev/nvme0n1p3", "type": "part", "fstype": "ext4",
                     "label": "Storage", "uuid": "22222222-3333-4444-8555-666666666666",
                     "mountpoints": [None], "ro": "0"},
                ],
            },
            {
                "name": "/dev/sdb",
                "type": "disk",
                "children": [
                    {"name": "/dev/sdb1", "type": "part", "fstype": "exfat",
                     "label": "CRUZER", "uuid": "33333333-4444-4555-8666-777777777777",
                     "mountpoints": [None], "ro": "0"}
                ],
            },
            {
                "name": "/dev/sdc",
                "type": "disk",
                "children": [
                    {"name": "/dev/sdc1", "type": "part", "fstype": "swap",
                     "label": None, "uuid": "44444444-5555-4666-8777-888888888888",
                     "mountpoints": [None], "ro": "0"},
                    {"name": "/dev/sdc2", "type": "part", "fstype": "crypto_LUKS",
                     "label": None, "uuid": "55555555-6666-4777-8888-999999999999",
                     "mountpoints": [None], "ro": "0"},
                ],
            },
        ]
    }


class AutomaticDataMountTests(unittest.TestCase):
    def test_discovers_all_supported_unmounted_data_filesystems(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "mnt"
            root.mkdir()
            os.environ["OUROBOROS_TEST_MOUNT_ROOT"] = str(root)
            try:
                volumes = MODULE.discover_volumes(sample_inventory())
                plans = MODULE.build_plan(volumes, "", root, uid=1000, gid=1000)
            finally:
                os.environ.pop("OUROBOROS_TEST_MOUNT_ROOT", None)
        self.assertEqual(len(plans), 2)
        self.assertEqual({Path(plan.target).name for plan in plans}, {"Storage", "CRUZER"})
        self.assertTrue(all(not plan.already_in_fstab for plan in plans))
        self.assertTrue(all("nofail" in plan.options for plan in plans))

    def test_storage_label_uses_its_matching_mountpoint(self):
        inventory = {"blockdevices": [
            {"name": "/dev/sda1", "type": "part", "fstype": "ext4",
             "label": "storage", "uuid": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
             "mountpoints": [None], "ro": "0"}
        ]}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "mnt"
            root.mkdir()
            os.environ["OUROBOROS_TEST_MOUNT_ROOT"] = str(root)
            try:
                plan = MODULE.build_plan(MODULE.discover_volumes(inventory), "", root)[0]
            finally:
                os.environ.pop("OUROBOROS_TEST_MOUNT_ROOT", None)
        self.assertNotEqual(plan.target, str(root / "storage"))
        self.assertIn("storage-", Path(plan.target).name)

    def test_system_boot_and_swap_are_skipped_but_desktop_removable_mounts_are_persisted(self):
        inventory = {"blockdevices": [
            {"name": "/dev/sda1", "type": "part", "fstype": "ext4", "label": "Root",
             "uuid": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee", "mountpoints": ["/"], "ro": "0"},
            {"name": "/dev/sda2", "type": "part", "fstype": "vfat", "label": "EFI",
             "uuid": "bbbbbbbb-cccc-4ddd-8eee-ffffffffffff", "mountpoints": ["/boot/efi"], "ro": "0"},
            {"name": "/dev/sdb1", "type": "part", "fstype": "swap", "label": "Swap",
             "uuid": "cccccccc-dddd-4eee-8fff-000000000000", "mountpoints": [None], "ro": "0"},
            {"name": "/dev/sdc1", "type": "part", "fstype": "ext4", "label": "USB",
             "uuid": "dddddddd-eeee-4fff-8000-111111111111", "mountpoints": ["/run/media/user/USB"], "ro": "0"},
        ]}
        volumes = MODULE.discover_volumes(inventory)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "mnt"
            root.mkdir()
            os.environ["OUROBOROS_TEST_MOUNT_ROOT"] = str(root)
            try:
                plans = MODULE.build_plan(volumes, "", root)
            finally:
                os.environ.pop("OUROBOROS_TEST_MOUNT_ROOT", None)
        self.assertEqual(len(plans), 1)
        self.assertEqual(Path(plans[0].target).name, "USB")
        self.assertFalse(plans[0].already_in_fstab)
        self.assertEqual(plans[0].volume.mounted_at, ("/run/media/user/USB",))

    def test_duplicate_filesystem_uuids_are_not_scheduled_twice(self):
        inventory = {"blockdevices": [
            {"name": "/dev/sda1", "type": "part", "fstype": "ext4", "label": "One",
             "uuid": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee", "mountpoints": [None], "ro": "0"},
            {"name": "/dev/sdb1", "type": "part", "fstype": "ext4", "label": "Two",
             "uuid": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee", "mountpoints": [None], "ro": "0"},
        ]}
        volumes = MODULE.discover_volumes(inventory)
        self.assertEqual(len(volumes), 1)

    def test_label_collisions_receive_unique_mountpoints(self):
        inventory = {"blockdevices": [
            {"name": "/dev/sda1", "type": "part", "fstype": "ext4", "label": "Data",
             "uuid": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee", "mountpoints": [None], "ro": "0"},
            {"name": "/dev/sdb1", "type": "part", "fstype": "ext4", "label": "Data",
             "uuid": "bbbbbbbb-cccc-4ddd-8eee-ffffffffffff", "mountpoints": [None], "ro": "0"},
        ]}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "mnt"
            root.mkdir()
            os.environ["OUROBOROS_TEST_MOUNT_ROOT"] = str(root)
            try:
                plans = MODULE.build_plan(MODULE.discover_volumes(inventory), "", root)
            finally:
                os.environ.pop("OUROBOROS_TEST_MOUNT_ROOT", None)
        self.assertEqual(len({plan.target for plan in plans}), 2)

    def test_existing_fstab_entry_is_reused_and_remounted(self):
        inventory = {"blockdevices": [
            {"name": "/dev/sda1", "type": "part", "fstype": "ext4", "label": "Storage",
             "uuid": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee", "mountpoints": [None], "ro": "0"}
        ]}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "mnt"
            root.mkdir()
            fstab = f"UUID=aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee {root / 'Archive'} ext4 defaults,nofail 0 2\\n"
            os.environ["OUROBOROS_TEST_MOUNT_ROOT"] = str(root)
            try:
                plans = MODULE.build_plan(MODULE.discover_volumes(inventory), fstab, root)
            finally:
                os.environ.pop("OUROBOROS_TEST_MOUNT_ROOT", None)
        self.assertEqual(len(plans), 1)
        self.assertTrue(plans[0].already_in_fstab)
        self.assertEqual(plans[0].target, str(root / "Archive"))

    def test_kingston_ssd_is_mounted_by_filesystem_label_without_model_allowlisting(self):
        inventory = {"blockdevices": [
            {"name": "/dev/sda", "type": "disk", "model": "KINGSTON SA400S37960G",
             "children": [
                 {"name": "/dev/sda1", "type": "part", "fstype": "ext4", "label": "SSD SATA",
                  "uuid": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee", "mountpoints": [None], "ro": "0"}
             ]}
        ]}
        volumes = MODULE.discover_volumes(inventory)
        self.assertEqual(volumes[0].model, "KINGSTON SA400S37960G")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "mnt"
            root.mkdir()
            os.environ["OUROBOROS_TEST_MOUNT_ROOT"] = str(root)
            try:
                plans = MODULE.build_plan(volumes, "", root)
            finally:
                os.environ.pop("OUROBOROS_TEST_MOUNT_ROOT", None)
        self.assertEqual(len(plans), 1)
        self.assertEqual(plans[0].target, str(root / "SSD SATA"))
        self.assertEqual(plans[0].volume.fstype, "ext4")
        self.assertFalse(plans[0].already_in_fstab)
        self.assertEqual(plans[0].fsck_pass, 0)
        self.assertIn("nofail", plans[0].options.split(","))

    def test_all_supported_sa400_model_label_and_filesystem_combinations_are_mounted(self):
        for model, label, fstype in (
            ("KINGSTON SA400S37960G", "Other", "ext4"),
            ("KINGSTON SA400S37960G", "SSD SATA", "ntfs3"),
            ("KINGSTON SA400S3960G", "SSD SATA", "ext4"),
        ):
            with self.subTest(model=model, label=label, fstype=fstype):
                inventory = {"blockdevices": [
                    {"name": "/dev/sda", "type": "disk", "model": model,
                     "children": [
                         {"name": "/dev/sda1", "type": "part", "fstype": fstype, "label": label,
                          "uuid": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee", "mountpoints": [None], "ro": "0"}
                     ]}
                ]}
                volumes = MODULE.discover_volumes(inventory)
                with tempfile.TemporaryDirectory() as temporary:
                    root = Path(temporary) / "mnt"
                    root.mkdir()
                    os.environ["OUROBOROS_TEST_MOUNT_ROOT"] = str(root)
                    try:
                        plans = MODULE.build_plan(volumes, "", root)
                    finally:
                        os.environ.pop("OUROBOROS_TEST_MOUNT_ROOT", None)
                self.assertEqual(len(plans), 1)
                self.assertEqual(plans[0].target, str(root / label))
                self.assertEqual(plans[0].volume.fstype, fstype)
                self.assertEqual(plans[0].fsck_pass, 0)

    def test_fstab_replacement_preserves_original_mode_and_owner(self):
        import stat
        import subprocess

        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "fstab"
            original = "# existing table\n"
            path.write_text(original, encoding="utf-8")
            path.chmod(0o644)
            before = path.stat()
            volume = MODULE.Volume(
                "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee", "ext4", "Archive", (), False
            )
            plan = MODULE.MountPlan(
                volume, str(Path(temporary) / "Archive"),
                "defaults,nofail,noatime", 0, False,
            )
            success = subprocess.CompletedProcess(
                args=["findmnt"], returncode=0, stdout="", stderr=""
            )
            with mock.patch.object(MODULE.subprocess, "run", return_value=success):
                MODULE._write_fstab(path, original, [plan])

            after = path.stat()
            self.assertEqual(stat.S_IMODE(after.st_mode), 0o644)
            self.assertEqual((after.st_uid, after.st_gid), (before.st_uid, before.st_gid))
            self.assertIn("UUID=aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee", path.read_text(encoding="utf-8"))

    def test_storage_label_can_use_storage_mountpoint(self):
        inventory = {"blockdevices": [
            {"name": "/dev/sda1", "type": "part", "fstype": "ext4", "label": "storage",
             "uuid": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee", "mountpoints": [None], "ro": "0"}
        ]}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "mnt"
            root.mkdir()
            os.environ["OUROBOROS_TEST_MOUNT_ROOT"] = str(root)
            try:
                plans = MODULE.build_plan(MODULE.discover_volumes(inventory), "", root)
            finally:
                os.environ.pop("OUROBOROS_TEST_MOUNT_ROOT", None)
        self.assertEqual(len(plans), 1)
        self.assertEqual(plans[0].target, str(root / "storage"))

    def test_filesystem_already_mounted_at_storage_is_persisted(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "mnt"
            root.mkdir()
            inventory = {"blockdevices": [
                {"name": "/dev/sda1", "type": "part", "fstype": "ext4", "label": "Personal",
                 "uuid": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
                 "mountpoints": [str(root / "storage")], "ro": "0"}
            ]}
            os.environ["OUROBOROS_TEST_MOUNT_ROOT"] = str(root)
            try:
                plans = MODULE.build_plan(MODULE.discover_volumes(inventory), "", root)
            finally:
                os.environ.pop("OUROBOROS_TEST_MOUNT_ROOT", None)
        self.assertEqual(len(plans), 1)
        self.assertFalse(plans[0].already_in_fstab)
        self.assertEqual(plans[0].target, str(root / "storage"))

    def test_user_data_filesystems_never_receive_automatic_fsck(self):
        volume = MODULE.Volume("aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee", "ext4", "Archive", (), False)
        options, fsck_pass = MODULE._options(volume, 1000, 1000)
        self.assertEqual(fsck_pass, 0)
        self.assertIn("noatime", options.split(","))

    def test_read_only_data_volume_is_mounted_read_only(self):
        inventory = {"blockdevices": [
            {"name": "/dev/sda1", "type": "part", "fstype": "ext4", "label": "Archive",
             "uuid": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee", "mountpoints": [None], "ro": "1"}
        ]}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "mnt"
            root.mkdir()
            os.environ["OUROBOROS_TEST_MOUNT_ROOT"] = str(root)
            try:
                plan = MODULE.build_plan(MODULE.discover_volumes(inventory), "", root)[0]
            finally:
                os.environ.pop("OUROBOROS_TEST_MOUNT_ROOT", None)
        self.assertIn("ro", plan.options.split(","))

    def test_conflicting_existing_fstab_type_is_rejected(self):
        inventory = {"blockdevices": [
            {"name": "/dev/sda1", "type": "part", "fstype": "ext4", "label": "Storage",
             "uuid": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee", "mountpoints": [None], "ro": "0"}
        ]}
        fstab = "UUID=aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee /mnt/storage xfs defaults 0 0\n"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "mnt"
            root.mkdir()
            os.environ["OUROBOROS_TEST_MOUNT_ROOT"] = str(root)
            try:
                with self.assertRaises(MODULE.MountPlanError):
                    MODULE.build_plan(MODULE.discover_volumes(inventory), fstab, root)
            finally:
                os.environ.pop("OUROBOROS_TEST_MOUNT_ROOT", None)


    def test_lsblk_falls_back_when_mountpoints_column_is_unavailable(self):
        legacy = (
            '{"blockdevices":[{"name":"/dev/sda1","type":"part",'
            '"fstype":"ext4","label":"Archive",'
            '"uuid":"aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",'
            '"mountpoint":null,"ro":false}]}'
        )
        failed = __import__("subprocess").CompletedProcess(
            args=["lsblk"], returncode=1, stdout="", stderr="lsblk: unknown column: MOUNTPOINTS"
        )
        succeeded = __import__("subprocess").CompletedProcess(
            args=["lsblk"], returncode=0, stdout=legacy, stderr=""
        )
        with mock.patch.object(MODULE.shutil, "which", return_value="/usr/bin/lsblk"), \
             mock.patch.object(MODULE.subprocess, "run", side_effect=[failed, succeeded]) as run:
            document = MODULE._load_lsblk(apply=False)
        self.assertEqual(document["blockdevices"][0]["mountpoints"], [])
        self.assertEqual(run.call_count, 2)
        self.assertIn("MOUNTPOINT", run.call_args.args[0][-1])

    def test_lsblk_failure_preserves_the_actual_read_only_error(self):
        failed = __import__("subprocess").CompletedProcess(
            args=["lsblk"], returncode=1, stdout="", stderr="permission denied reading /sys"
        )
        with mock.patch.object(MODULE.shutil, "which", return_value="/usr/bin/lsblk"), \
             mock.patch.object(MODULE.subprocess, "run", return_value=failed):
            with self.assertRaisesRegex(MODULE.MountPlanError, "permission denied reading /sys"):
                MODULE._load_lsblk(apply=False)

    def test_missing_lsblk_reports_the_required_official_package(self):
        with mock.patch.object(MODULE.shutil, "which", return_value=None):
            with self.assertRaisesRegex(MODULE.MountPlanError, "util-linux"):
                MODULE._load_lsblk(apply=False)


if __name__ == "__main__":
    unittest.main()
