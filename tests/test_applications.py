from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "install"))
import install_applications  # noqa: E402


class ApplicationManifestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = install_applications.load_manifest()

    def test_native_is_default_and_flatpak_is_limited_to_fallbacks(self):
        packages = self.manifest["packages"]
        native = {name for name, item in packages.items() if item["source"] == "official"}
        fallback = {name for name, item in packages.items() if item["source"] == "flatpak"}
        self.assertEqual(native, {
            "firefox", "easyeffects", "qpwgraph", "guitarix", "calf-plugins",
            "steam", "steam-32bit-mesa", "steam-32bit-vulkan-radeon", "prismlauncher", "reaper", "spotify", "hyprshot", "imv",
        })
        self.assertEqual(fallback, {"heroic-games-launcher", "discord", "whatsie"})

    def test_rpcs3_is_not_in_the_managed_application_set(self):
        self.assertNotIn("rpcs3", self.manifest["packages"])
        app_ids = {item.get("app_id") for item in self.manifest["packages"].values()}
        self.assertNotIn("net.rpcs3.RPCS3", app_ids)

    def test_single_fixed_workstation_set_contains_every_application(self):
        self.assertEqual(set(self.manifest), {"workstation", "packages"})
        selected = install_applications.resolve_applications(self.manifest)
        names = {item["name"] for item in selected}
        self.assertEqual(names, set(self.manifest["packages"]))
        self.assertEqual(len(selected), len(self.manifest["packages"]))
        self.assertEqual(len(names), 16)

    def test_complete_set_includes_native_amd_gaming_support_and_all_fallbacks(self):
        selected = install_applications.resolve_applications(self.manifest)
        by_name = {item["name"]: item for item in selected}
        self.assertEqual(by_name["steam-32bit-mesa"]["package"], "lib32-mesa")
        self.assertEqual(by_name["steam-32bit-vulkan-radeon"]["package"], "lib32-vulkan-radeon")
        self.assertTrue(all(by_name[name]["repository"] == "multilib"
                            for name in ("steam-32bit-mesa", "steam-32bit-vulkan-radeon", "steam")))
        fallbacks = {name for name, item in by_name.items() if item["source"] == "flatpak"}
        self.assertEqual(fallbacks, {"heroic-games-launcher", "discord", "whatsie"})

    def test_hyprshot_is_a_required_official_extra_application(self):
        self.assertIn("hyprshot", self.manifest["workstation"]["packages"])
        self.assertEqual(
            self.manifest["packages"]["hyprshot"],
            {"source": "official", "package": "hyprshot", "repository": "extra"},
        )

    def test_imv_is_a_required_official_extra_image_viewer(self):
        self.assertIn("imv", self.manifest["workstation"]["packages"])
        self.assertEqual(
            self.manifest["packages"]["imv"],
            {"source": "official", "package": "imv", "repository": "extra"},
        )

    def test_firefox_is_stable_native_package(self):
        package = self.manifest["packages"]["firefox"]
        self.assertEqual(package, {"source": "official", "package": "firefox", "repository": "extra"})
        self.assertNotIn("firefox-nightly", self.manifest["packages"])

    def test_all_sources_are_explicitly_allowed(self):
        self.assertTrue(all(p["source"] in {"official", "flatpak"}
                            for p in self.manifest["packages"].values()))

    def test_manifest_rejects_aur_and_unknown_sources(self):
        for source in ("aur", "git", "official-untrusted"):
            content = f'[workstation]\npackages=["sample"]\n[packages.sample]\nsource="{source}"\npackage="sample"\n'
            with self.subTest(source=source), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "applications.toml"
                path.write_text(content, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "source must be official or flatpak"):
                    install_applications.load_manifest(path)

    def test_native_records_require_package_names_and_no_flatpak_fields(self):
        cases = [
            '[workstation]\npackages=["sample"]\n[packages.sample]\nsource="official"\npackage="../bad"\n',
            '[workstation]\npackages=["sample"]\n[packages.sample]\nsource="official"\npackage="firefox"\napp_id="org.example.App"\n',
        ]
        for content in cases:
            with self.subTest(content=content), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "applications.toml"
                path.write_text(content, encoding="utf-8")
                with self.assertRaises(ValueError):
                    install_applications.load_manifest(path)

    def test_flatpak_records_require_valid_ids_and_branches(self):
        cases = [
            '[workstation]\npackages=["sample"]\n[packages.sample]\nsource="flatpak"\napp_id="invalid"\n',
            '[workstation]\npackages=["sample"]\n[packages.sample]\nsource="flatpak"\napp_id="org.example.App"\nbranch="../unsafe"\n',
        ]
        for content in cases:
            with self.subTest(content=content), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "applications.toml"
                path.write_text(content, encoding="utf-8")
                with self.assertRaises(ValueError):
                    install_applications.load_manifest(path)

    def test_fixed_workstation_set_has_no_duplicate_applications(self):
        selected = install_applications.resolve_applications(self.manifest)
        names = [item["name"] for item in selected]
        self.assertEqual(len(names), len(set(names)))

    def test_cli_rejects_application_subset_selection(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "install" / "install_applications.py"),
             "--profile", "gaming"],
            check=False, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("unrecognized arguments: --profile", result.stderr)

    def test_legacy_profile_schema_is_rejected(self):
        lines = [
            '[profiles.desktop]',
            'packages=["sample"]',
            '[packages.sample]',
            'source="official"',
            'package="sample"',
            'repository="extra"',
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "applications.toml"
            path.write_text("\n".join(lines), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "one fixed workstation set"):
                install_applications.load_manifest(path)

    def test_manifest_rejects_non_string_fields_and_unknown_record_keys(self):
        cases = [
            [
                '[workstation]', 'packages=["sample"]', '[packages.sample]',
                'source="official"', 'package=42', 'repository="extra"',
            ],
            [
                '[workstation]', 'packages=["sample"]', '[packages.sample]',
                'source="flatpak"', 'app_id=42',
            ],
            [
                '[workstation]', 'packages=["sample"]', '[packages.sample]',
                'source="flatpak"', 'app_id="org.example.App"', 'branch=42',
            ],
            [
                '[workstation]', 'packages=["sample"]', '[packages.sample]',
                'source="official"', 'package="sample"', 'repository="extra"',
                'unknown="field"',
            ],
        ]
        for lines in cases:
            with self.subTest(lines=lines), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "applications.toml"
                path.write_text("\n".join(lines), encoding="utf-8")
                with self.assertRaises(ValueError):
                    install_applications.load_manifest(path)

    def test_fixed_workstation_schema_rejects_duplicates_and_unselected_records(self):
        duplicate = [
            '[workstation]', 'packages=["sample","sample"]', '[packages.sample]',
            'source="official"', 'package="sample"', 'repository="extra"',
        ]
        unselected = [
            '[workstation]', 'packages=["sample"]', '[packages.sample]',
            'source="official"', 'package="sample"', 'repository="extra"',
            '[packages.other]', 'source="official"', 'package="other"',
            'repository="extra"',
        ]
        for lines, expected in (
            (duplicate, "duplicate"),
            (unselected, "every declared application"),
        ):
            with self.subTest(expected=expected), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "applications.toml"
                path.write_text("\n".join(lines), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, expected):
                    install_applications.load_manifest(path)

    def test_manifest_rejects_unknown_application_reference(self):
        content = '[workstation]\npackages=["missing"]\n[packages.present]\nsource="official"\npackage="present"\nrepository="extra"\n'
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "applications.toml"
            path.write_text(content, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unknown application"):
                install_applications.load_manifest(path)

    def test_apply_reports_success_when_all_fixed_workstation_apps_are_installed(self):
        data = {
            "workstation": {"packages": ["firefox", "discord"]},
            "packages": {
                "firefox": {"source": "official", "package": "firefox", "repository": "extra"},
                "discord": {"source": "flatpak", "app_id": "com.discordapp.Discord"},
            },
        }
        with patch.object(sys, "argv", ["install_applications.py", "--dry-run"]), \
             patch.object(install_applications.os, "geteuid", return_value=1000), \
             patch.object(install_applications, "load_manifest", return_value=data), \
             patch.object(install_applications, "preflight", return_value=([], [], [])), \
             patch.object(install_applications, "flatpak_remote_configured", side_effect=AssertionError("no remote setup needed")), \
             patch("builtins.print") as output:
            result = install_applications.main()
        self.assertEqual(result, 0)
        output.assert_any_call("All selected applications are already installed.")

    def test_apply_is_unattended_after_preflight(self):
        data = {
            "workstation": {"packages": ["firefox", "discord"]},
            "packages": {
                "firefox": {"source": "official", "package": "firefox", "repository": "extra"},
                "discord": {"source": "flatpak", "app_id": "com.discordapp.Discord"},
            },
        }
        selected = install_applications.resolve_applications(data)
        native_pending = [selected[0]]
        flatpak_pending = [selected[1]]
        with patch.object(sys, "argv", ["install_applications.py", "--apply"]), \
             patch.object(install_applications.os, "geteuid", return_value=1000), \
             patch.object(install_applications, "Path") as path_factory, \
             patch.object(install_applications, "load_manifest", return_value=data), \
             patch.object(install_applications, "preflight",
                          return_value=(native_pending, flatpak_pending, [])), \
             patch.object(install_applications, "prepare_flatpak_apps", return_value=0) as prepare, \
             patch.object(install_applications, "install_official_apps", return_value=0) as install_native, \
             patch.object(install_applications, "install_flatpak_apps", return_value=0) as install_flatpak, \
             patch("builtins.input", side_effect=AssertionError("apply mode must not prompt")) as prompt:
            path_factory.return_value.is_file.return_value = True
            path_factory.return_value.read_text.return_value = "ID=arch\\n"
            result = install_applications.main()
        self.assertEqual(result, 0)
        prepare.assert_called_once_with([selected[1]])
        install_native.assert_called_once_with([selected[0]])
        install_flatpak.assert_called_once_with([selected[1]])
        prompt.assert_not_called()

    def test_verify_mode_passes_only_when_every_fixed_application_is_installed(self):
        data = {
            "workstation": {"packages": ["firefox", "discord"]},
            "packages": {
                "firefox": {"source": "official", "package": "firefox", "repository": "extra"},
                "discord": {"source": "flatpak", "app_id": "com.discordapp.Discord"},
            },
        }
        with patch.object(sys, "argv", ["install_applications.py", "--verify"]), \
             patch.object(install_applications.os, "geteuid", return_value=1000), \
             patch.object(install_applications, "load_manifest", return_value=data), \
             patch.object(install_applications, "preflight", return_value=([], [], [])), \
             patch("builtins.print") as output:
            result = install_applications.main()
        self.assertEqual(result, 0)
        output.assert_any_call("Verified all 2 workstation applications and their approved package origins.")

    def test_verify_mode_fails_when_any_fixed_application_is_missing(self):
        data = {
            "workstation": {"packages": ["firefox", "discord"]},
            "packages": {
                "firefox": {"source": "official", "package": "firefox", "repository": "extra"},
                "discord": {"source": "flatpak", "app_id": "com.discordapp.Discord"},
            },
        }
        with patch.object(sys, "argv", ["install_applications.py", "--verify"]), \
             patch.object(install_applications.os, "geteuid", return_value=1000), \
             patch.object(install_applications, "load_manifest", return_value=data), \
             patch.object(install_applications, "preflight", return_value=([data["packages"]["firefox"] | {"name": "firefox"}], [], [])):
            result = install_applications.main()
        self.assertEqual(result, 5)

    def test_flatpak_origin_rejects_embedded_newline(self):
        result = subprocess.CompletedProcess(
            args=["flatpak", "info"], returncode=0, stdout="flathub\nother\n", stderr=""
        )
        with patch.object(install_applications, "run_output", return_value=result):
            origin, error = install_applications.flatpak_app_origin("org.example.App")
        self.assertIsNone(origin)
        self.assertIsNotNone(error)

    def test_native_preflight_uses_only_approved_repositories(self):
        selected = [{"name": "firefox", "source": "official", "package": "firefox", "repository": "extra"}]
        with patch.object(install_applications.shutil, "which", return_value="/usr/bin/pacman"), \
             patch.object(install_applications, "configured_pacman_repositories",
                          return_value=({"core", "extra", "multilib"}, None)), \
             patch.object(install_applications, "foreign_package_names", return_value=(set(), None)), \
             patch.object(install_applications, "run_check", side_effect=[True, False]):
            native, flatpak, blockers = install_applications.preflight(selected)
        self.assertEqual(native, selected)
        self.assertFalse(flatpak)
        self.assertFalse(blockers)

    def test_native_preflight_ignores_testing_repositories_during_read_only_plan(self):
        selected = [{"name": "firefox", "source": "official", "package": "firefox", "repository": "extra"}]
        with patch.object(install_applications.shutil, "which", return_value="/usr/bin/pacman"), \
             patch.object(install_applications, "configured_pacman_repositories",
                          return_value=({"core", "extra", "multilib", "core-testing"}, None)), \
             patch.object(install_applications, "foreign_package_names", return_value=(set(), None)), \
             patch.object(install_applications, "run_check", side_effect=[True, False]) as run:
            native, flatpak, blockers = install_applications.preflight(selected)
        self.assertEqual(native, selected)
        self.assertFalse(flatpak)
        self.assertFalse(blockers)
        self.assertEqual(run.call_args_list[0].args[0], ["pacman", "-Si", "extra/firefox"])

    def test_configured_pacman_repositories_filters_testing_repositories(self):
        result = subprocess.CompletedProcess(
            args=["pacman-conf", "--repo-list"], returncode=0,
            stdout="core\nextra\nmultilib\ncore-testing\nextra-testing\n", stderr=""
        )
        with patch.object(install_applications.shutil, "which", return_value="/usr/bin/pacman-conf"), \
             patch.object(install_applications, "run_output", return_value=result):
            repositories, error = install_applications.configured_pacman_repositories()
        self.assertEqual(repositories, {"core", "extra", "multilib"})
        self.assertIsNone(error)

    def test_configured_pacman_repositories_rejects_third_party_repositories(self):
        result = subprocess.CompletedProcess(
            args=["pacman-conf", "--repo-list"], returncode=0,
            stdout="core\nextra\nmultilib\nchaotic-aur\n", stderr=""
        )
        with patch.object(install_applications.shutil, "which", return_value="/usr/bin/pacman-conf"), \
             patch.object(install_applications, "run_output", return_value=result):
            repositories, error = install_applications.configured_pacman_repositories()
        self.assertIn("chaotic-aur", repositories)
        self.assertIn("unapproved Pacman repositories", error)

    def test_installed_native_package_from_foreign_source_is_rejected(self):
        selected = [{"name": "firefox", "source": "official", "package": "firefox", "repository": "extra"}]
        with patch.object(install_applications.shutil, "which", return_value="/usr/bin/pacman"), \
             patch.object(install_applications, "configured_pacman_repositories",
                          return_value=({"core", "extra"}, None)), \
             patch.object(install_applications, "foreign_package_names", return_value=({"firefox"}, None)), \
             patch.object(install_applications, "run_check", side_effect=[True, True]):
            native, flatpak, blockers = install_applications.preflight(selected)
        self.assertFalse(native)
        self.assertTrue(any("foreign package" in item for item in blockers))

    def test_official_package_source_is_verified_even_when_installed(self):
        selected = [{"name": "firefox", "source": "official", "package": "firefox", "repository": "extra"}]
        with patch.object(install_applications.shutil, "which", return_value="/usr/bin/pacman"), \
             patch.object(install_applications, "configured_pacman_repositories",
                          return_value=({"core", "extra"}, None)), \
             patch.object(install_applications, "foreign_package_names", return_value=(set(), None)), \
             patch.object(install_applications, "run_check", return_value=False):
            native, flatpak, blockers = install_applications.preflight(selected)
        self.assertFalse(native)
        self.assertTrue(any("not available in the official extra repository" in item for item in blockers))

    def test_native_manifest_requires_an_official_repository(self):
        content = '[workstation]\npackages=["sample"]\n[packages.sample]\nsource="official"\npackage="sample"\nrepository="chaotic-aur"\n'
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "applications.toml"
            path.write_text(content, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "repository must be one of"):
                install_applications.load_manifest(path)

    def test_native_install_uses_repository_qualified_targets(self):
        selected = [{"name": "firefox", "source": "official", "package": "firefox", "repository": "extra"}]
        with patch.object(install_applications.subprocess, "run") as run:
            run.return_value.returncode = 0
            result = install_applications.install_official_apps(selected)
        self.assertEqual(result, 0)
        self.assertEqual(run.call_args.args[0][-1], "extra/firefox")

    def test_native_package_missing_from_official_repositories_blocks(self):
        selected = [{"name": "firefox", "source": "official", "package": "firefox", "repository": "extra"}]
        with patch.object(install_applications.shutil, "which", return_value="/usr/bin/pacman"), \
             patch.object(install_applications, "configured_pacman_repositories",
                          return_value=({"core", "extra"}, None)), \
             patch.object(install_applications, "foreign_package_names", return_value=(set(), None)), \
             patch.object(install_applications, "run_check", return_value=False):
            native, flatpak, blockers = install_applications.preflight(selected)
        self.assertFalse(native)
        self.assertTrue(any("official extra repository" in item for item in blockers))

    def test_empty_foreign_package_query_accepts_pacman_empty_result(self):
        result = subprocess.CompletedProcess(
            args=["pacman", "-Qm"], returncode=1, stdout="", stderr=""
        )
        with patch.object(install_applications, "run_output", return_value=result):
            names, error = install_applications.foreign_package_names()
        self.assertEqual(names, set())
        self.assertIsNone(error)

    def test_foreign_package_query_rejects_unexpected_failure(self):
        result = subprocess.CompletedProcess(
            args=["pacman", "-Qm"], returncode=1, stdout="", stderr="database error"
        )
        with patch.object(install_applications, "run_output", return_value=result):
            names, error = install_applications.foreign_package_names()
        self.assertEqual(names, set())
        self.assertIsNotNone(error)

    def test_steam_requires_the_official_multilib_repository(self):
        selected = [{"name": "steam", "source": "official", "package": "steam", "repository": "multilib"}]
        with (patch.object(install_applications.shutil, "which", return_value="/usr/bin/pacman"),
              patch.object(install_applications, "configured_pacman_repositories",
                           return_value=({"core", "extra"}, None)),
              patch.object(install_applications, "foreign_package_names", return_value=(set(), None)),
              patch.object(install_applications, "run_check") as run):
            native, flatpak, blockers = install_applications.preflight(selected)
        self.assertFalse(native)
        self.assertFalse(flatpak)
        self.assertTrue(any("[multilib]" in item for item in blockers))
        run.assert_not_called()

    def test_flatpak_fallback_is_verified_before_native_transaction(self):
        selected = [{"name": "discord", "source": "flatpak", "app_id": "com.discordapp.Discord"}]
        with patch.object(install_applications.shutil, "which", return_value="/usr/bin/flatpak"), \
             patch.object(install_applications.subprocess, "run") as run, \
             patch.object(install_applications, "run_check") as check:
            run.return_value.returncode = 0
            run.return_value.stdout = "flathub https://dl.flathub.org/repo/\n"
            check.side_effect = [False, False]
            result = install_applications.prepare_flatpak_apps(selected)
        self.assertEqual(result, 4)
        self.assertIn("remote-info", check.call_args_list[-1].args[0])

    def test_flathub_remote_url_is_verified(self):
        with patch.object(install_applications.shutil, "which", return_value="/usr/bin/flatpak"), \
             patch.object(install_applications.subprocess, "run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = "flathub https://dl.flathub.org/repo/\n"
            self.assertTrue(install_applications.flatpak_remote_configured())
            run.return_value.stdout = "flathub https://mirror.example.invalid/repo/\n"
            self.assertFalse(install_applications.flatpak_remote_configured())

    def test_flatpak_remote_parser_rejects_additional_system_remote(self):
        result = subprocess.CompletedProcess(
            args=["flatpak", "remotes"],
            returncode=0,
            stdout="flathub https://dl.flathub.org/repo/\nthird-party https://example.invalid/\n",
            stderr="",
        )
        with patch.object(install_applications.shutil, "which", return_value="/usr/bin/flatpak"), \
             patch.object(install_applications, "run_output", return_value=result) as run:
            remotes, error = install_applications.flatpak_system_remotes()
        self.assertIn("third-party", remotes)
        self.assertIn("unapproved system Flatpak remotes", error)
        self.assertIn("--show-disabled", run.call_args.args[0])

    def test_provenance_probe_uses_fixed_system_path(self):
        completed = subprocess.CompletedProcess(
            args=["pacman", "-Q"], returncode=0, stdout="sample 1.0\n", stderr=""
        )
        with patch.object(install_applications.subprocess, "run", return_value=completed) as run:
            install_applications.run_output(["pacman", "-Q"])
        self.assertEqual(run.call_args.kwargs["env"]["PATH"], "/usr/bin:/bin")
        self.assertFalse(run.call_args.kwargs["shell"])

    def test_existing_non_flathub_remote_named_flathub_is_rejected(self):
        selected = [{"name": "discord", "source": "flatpak", "app_id": "com.discordapp.Discord"}]
        with patch.object(install_applications.shutil, "which", return_value="/usr/bin/flatpak"), \
             patch.object(install_applications.subprocess, "run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = "flathub https://mirror.example.invalid/repo/\n"
            result = install_applications.prepare_flatpak_apps(selected)
        self.assertEqual(result, 4)

    def test_flatpak_fallback_can_bootstrap_from_official_arch_repo(self):
        selected = [{"name": "discord", "source": "flatpak", "app_id": "com.discordapp.Discord"}]
        with patch.object(install_applications.shutil, "which",
                          side_effect=lambda name, path=None: "/usr/bin/pacman" if name == "pacman" else None), \
             patch.object(install_applications, "configured_pacman_repositories",
                          return_value=({"core", "extra"}, None)), \
             patch.object(install_applications, "foreign_package_names", return_value=(set(), None)), \
             patch.object(install_applications, "run_check", side_effect=[True, False]), \
             patch.object(install_applications, "flatpak_system_remotes", return_value=({}, None)):
            native, flatpak, blockers = install_applications.preflight(
                selected, flatpak_will_be_installed=True
            )
        self.assertEqual(flatpak, selected)
        self.assertFalse(native)
        self.assertFalse(blockers)

    def test_flathub_lookup_failure_blocks_fallback(self):
        selected = [{"name": "discord", "source": "flatpak", "app_id": "com.discordapp.Discord"}]
        with patch.object(install_applications.shutil, "which", return_value="/usr/bin/flatpak"), \
             patch.object(install_applications, "configured_pacman_repositories",
                          return_value=({"core", "extra"}, None)), \
             patch.object(install_applications, "foreign_package_names", return_value=(set(), None)), \
             patch.object(install_applications, "flatpak_system_remotes",
                          return_value=({"flathub": install_applications.FLATHUB_REPO_URL.rstrip("/")}, None)), \
             patch.object(install_applications, "run_check", side_effect=[True, True, False, False]):
            native, flatpak, blockers = install_applications.preflight(selected)
        self.assertEqual(flatpak, selected)
        self.assertFalse(native)
        self.assertTrue(any("unavailable" in item for item in blockers))

    def test_flatpak_preflight_rejects_other_system_remotes(self):
        selected = [{"name": "discord", "source": "flatpak", "app_id": "com.discordapp.Discord"}]
        with patch.object(install_applications.shutil, "which", return_value="/usr/bin/flatpak"), \
             patch.object(install_applications, "configured_pacman_repositories",
                          return_value=({"core", "extra"}, None)), \
             patch.object(install_applications, "foreign_package_names", return_value=(set(), None)), \
             patch.object(install_applications, "flatpak_system_remotes",
                          return_value=({"flathub": install_applications.FLATHUB_REPO_URL.rstrip("/"), "third-party": "https://example.invalid/"}, "unapproved system Flatpak remotes are enabled: third-party")), \
             patch.object(install_applications, "run_check", side_effect=[True, True, False]):
            native, flatpak, blockers = install_applications.preflight(selected)
        self.assertFalse(native)
        self.assertTrue(any("unapproved system Flatpak remotes" in item for item in blockers))

    def test_installed_flatpak_from_non_flathub_origin_is_rejected(self):
        selected = [{"name": "discord", "source": "flatpak", "app_id": "com.discordapp.Discord"}]
        with patch.object(install_applications.shutil, "which", return_value="/usr/bin/flatpak"), \
             patch.object(install_applications, "configured_pacman_repositories",
                          return_value=({"core", "extra"}, None)), \
             patch.object(install_applications, "foreign_package_names", return_value=(set(), None)), \
             patch.object(install_applications, "flatpak_system_remotes",
                          return_value=({"flathub": install_applications.FLATHUB_REPO_URL.rstrip("/")}, None)), \
             patch.object(install_applications, "run_check", side_effect=[True, True, True]), \
             patch.object(install_applications, "flatpak_app_origin", return_value=("third-party", None)):
            native, flatpak, blockers = install_applications.preflight(selected)
        self.assertFalse(native)
        self.assertTrue(any("unapproved Flatpak origin" in item for item in blockers))


if __name__ == "__main__":
    unittest.main()
