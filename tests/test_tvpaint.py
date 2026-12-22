"""TVPaint profile delivery, without touching the workstation's real profiles."""
import contextlib
import io
import json
import os
from dataclasses import replace
from unittest.mock import patch

from localiser.__main__ import main
from localiser.errors import LocaliserError, ReleaseUnavailableError
from localiser.launch import launch_environment
from localiser.layout import DataLayout
from localiser.status import CURRENT, ERROR, UPDATE_AVAILABLE, check_entry, sync_entry
from localiser.sync import prepared_release, sync_release
from localiser import tvpaint
from localiser.tvpaint import profile_targets
from localiser_tray.blueprint import blueprint_sources
from localiser_tray import model

from .helpers import WorkstationTestCase


class TVPaintTests(WorkstationTestCase):
    def setUp(self):
        super().setUp()
        self.appdata = self.tmp / "appdata"
        self.standard = self.appdata / "tvp animation 11" / "default"
        self.pro = self.appdata / "tvp animation 11 pro" / "default"
        self.standard.mkdir(parents=True)
        self.pro.mkdir(parents=True)
        self.env = {"APPDATA": str(self.appdata)}
        self.platform = patch("localiser.tvpaint.sys.platform", "win32")
        self.platform.start()
        self.addCleanup(self.platform.stop)

    def test_sync_reconciles_managed_files_in_both_profiles_and_retains_unmanaged_files(self):
        for root in (self.standard, self.pro):
            (root / "george").mkdir(parents=True)
            (root / "george" / "tls-tool.grg").write_text("old")
            (root / "george" / "artist.grg").write_text("personal")
            (root / "config.ini").write_text("old config")
        self.publish("tvpaint", "1.0", {
            "profile/george/tls-tool.grg": "studio",
            "profile/george/sub/tls-nested.grg": "nested",
            "profile/george/.gitkeep": "",
            "profile/icons/tls-icon.txt": "icon",
            "profile/config.ini": "studio config",
            "README.md": "not deployed",
        })
        self.write_studio_config({"tvpaint": {"11": "1.0"}})
        self.assertEqual(sync_entry("tvpaint", "11", self.config, self.env).state, CURRENT)
        for root in (self.standard, self.pro):
            self.assertEqual((root / "george" / "tls-tool.grg").read_text(), "studio")
            self.assertEqual((root / "george" / "tls-nested.grg").read_text(), "nested")
            self.assertEqual((root / "george" / "artist.grg").read_text(), "personal")
            self.assertEqual((root / "icons" / "tls-icon.txt").read_text(), "icon")
            self.assertEqual((root / "config.ini").read_text(), "studio config")
            self.assertFalse((root / "george" / ".gitkeep").exists())
            self.assertFalse((root / "README.md").exists())
            (root / "george" / "tls-tool.grg").write_text("locally edited")
            (root / "george" / "personal.grg").write_text("personal")
        self.publish("tvpaint", "2.0", {"profile/george/tls-new.grg": "new"})
        self.write_studio_config({"tvpaint": {"11": "2.0"}})
        self.assertEqual(sync_entry("tvpaint", "11", self.config, self.env).state, CURRENT)
        for root in (self.standard, self.pro):
            self.assertFalse((root / "george" / "tls-tool.grg").exists())
            self.assertFalse((root / "config.ini").exists())
            self.assertEqual((root / "george" / "tls-new.grg").read_text(), "new")
            self.assertEqual((root / "george" / "personal.grg").read_text(), "personal")
            self.assertEqual((root / "george" / "artist.grg").read_text(), "personal")
        self.assertEqual(prepared_release("tvpaint", "11", self.config).release_id, "2.0")

    def test_checks_detect_edits_or_missing_managed_files_and_sync_repairs_them(self):
        self.publish("tvpaint", "1.0", {"profile/george/tls-tool.grg": "studio"})
        self.write_studio_config({"tvpaint": {"11": "1.0"}})
        sync_release("tvpaint", "11", self.config, self.env)
        (self.standard / "george" / "tls-tool.grg").write_text("edited")
        (self.pro / "george" / "tls-tool.grg").unlink()
        self.assertEqual(check_entry("tvpaint", "11", self.config, self.env).state, UPDATE_AVAILABLE)
        self.assertEqual(sync_entry("tvpaint", "11", self.config, self.env).state, CURRENT)
        for root in (self.standard, self.pro):
            self.assertEqual((root / "george" / "tls-tool.grg").read_text(), "studio")
        with patch("localiser.tvpaint.shutil.copyfile", side_effect=AssertionError("unchanged file was copied")):
            sync_release("tvpaint", "11", self.config, self.env)

    def test_new_bundle_replaces_locally_edited_managed_files(self):
        self.publish("tvpaint", "1.0", {"profile/george/tls-tool.grg": "old"})
        self.write_studio_config({"tvpaint": {"11": "1.0"}})
        sync_release("tvpaint", "11", self.config, self.env)
        (self.standard / "george" / "tls-tool.grg").write_text("edited")
        self.publish("tvpaint", "2.0", {"profile/george/tls-tool.grg": "new"})
        self.write_studio_config({"tvpaint": {"11": "2.0"}})
        sync_release("tvpaint", "11", self.config, self.env)
        for root in (self.standard, self.pro):
            self.assertEqual((root / "george" / "tls-tool.grg").read_text(), "new")

    def test_removed_managed_file_can_become_a_directory_in_the_next_bundle(self):
        self.publish("tvpaint", "1.0", {"profile/icons/tls-tool": "old"})
        self.write_studio_config({"tvpaint": {"11": "1.0"}})
        sync_release("tvpaint", "11", self.config, self.env)
        self.publish("tvpaint", "2.0", {"profile/icons/tls-tool/icon.txt": "new"})
        self.write_studio_config({"tvpaint": {"11": "2.0"}})
        sync_release("tvpaint", "11", self.config, self.env)
        for root in (self.standard, self.pro):
            self.assertEqual((root / "icons" / "tls-tool" / "icon.txt").read_text(), "new")

    def test_interrupted_write_is_recovered_before_a_different_bundle_is_deployed(self):
        self.publish("tvpaint", "1.0", {"profile/george/tls-old.grg": "old"})
        self.write_studio_config({"tvpaint": {"11": "1.0"}})
        write_state = tvpaint.atomic_write_text

        def fail_after_install(path, text):
            state = json.loads(text)
            profile = state.get("profiles", {}).get(str(self.standard), {})
            if "george/tls-old.grg" in profile.get("files", {}) and "pending" not in profile:
                raise PermissionError("interrupted after replacement")
            write_state(path, text)

        with patch("localiser.tvpaint.atomic_write_text", side_effect=fail_after_install):
            self.assertEqual(sync_entry("tvpaint", "11", self.config, self.env).state, ERROR)
        self.assertTrue((self.standard / "george" / "tls-old.grg").is_file())
        self.publish("tvpaint", "2.0", {"profile/george/tls-new.grg": "new"})
        self.write_studio_config({"tvpaint": {"11": "2.0"}})
        self.assertEqual(sync_entry("tvpaint", "11", self.config, self.env).state, CURRENT)
        self.assertFalse((self.standard / "george" / "tls-old.grg").exists())
        self.assertEqual((self.standard / "george" / "tls-new.grg").read_text(), "new")

    def test_interrupted_removal_is_recorded_on_retry(self):
        self.publish("tvpaint", "1.0", {"profile/george/tls-old.grg": "old"})
        self.write_studio_config({"tvpaint": {"11": "1.0"}})
        sync_release("tvpaint", "11", self.config, self.env)
        self.publish("tvpaint", "2.0", {"profile/george/tls-new.grg": "new"})
        self.write_studio_config({"tvpaint": {"11": "2.0"}})
        write_state = tvpaint.atomic_write_text

        def fail_after_removal(path, text):
            state = json.loads(text)
            profile = state.get("profiles", {}).get(str(self.standard), {})
            if state.get("in_progress") and not profile.get("files"):
                raise PermissionError("interrupted after removal")
            write_state(path, text)

        with patch("localiser.tvpaint.atomic_write_text", side_effect=fail_after_removal):
            self.assertEqual(sync_entry("tvpaint", "11", self.config, self.env).state, ERROR)
        self.assertFalse((self.standard / "george" / "tls-old.grg").exists())
        self.assertEqual(sync_entry("tvpaint", "11", self.config, self.env).state, CURRENT)
        self.assertEqual((self.standard / "george" / "tls-new.grg").read_text(), "new")

    def test_case_only_bundle_path_change_does_not_remove_the_file_on_windows(self):
        self.publish("tvpaint", "1.0", {"profile/CustomPanel/TLS-Tool.txt": "old"})
        self.write_studio_config({"tvpaint": {"11": "1.0"}})
        sync_release("tvpaint", "11", self.config, self.env)
        self.publish("tvpaint", "2.0", {"profile/custompanel/tls-tool.txt": "new"})
        self.write_studio_config({"tvpaint": {"11": "2.0"}})
        sync_release("tvpaint", "11", self.config, self.env)
        self.assertEqual((self.standard / "custompanel" / "tls-tool.txt").read_text(), "new")

    def test_returning_profile_removes_previously_managed_files(self):
        self.publish("tvpaint", "1.0", {"profile/george/tls-old.grg": "old"})
        self.write_studio_config({"tvpaint": {"11": "1.0"}})
        sync_release("tvpaint", "11", self.config, self.env)
        missing = self.pro.parent / "not-yet"
        self.pro.rename(missing)
        self.publish("tvpaint", "2.0", {"profile/george/tls-new.grg": "new"})
        self.write_studio_config({"tvpaint": {"11": "2.0"}})
        sync_release("tvpaint", "11", self.config, self.env)
        missing.rename(self.pro)
        self.assertEqual(check_entry("tvpaint", "11", self.config, self.env).state, UPDATE_AVAILABLE)
        sync_release("tvpaint", "11", self.config, self.env)
        self.assertFalse((self.pro / "george" / "tls-old.grg").exists())
        self.assertEqual((self.pro / "george" / "tls-new.grg").read_text(), "new")

    def test_legacy_state_claims_only_files_matching_the_previously_deployed_bundle(self):
        self.publish("tvpaint", "1.0", {
            "profile/george/tls-old.grg": "old",
            "profile/george/tls-edited.grg": "original",
        })
        self.write_studio_config({"tvpaint": {"11": "1.0"}})
        sync_release("tvpaint", "11", self.config, self.env)
        for root in (self.standard, self.pro):
            (root / "george" / "theline").mkdir()
            for name in ("tls-old.grg", "tls-edited.grg"):
                (root / "george" / name).rename(root / "george" / "theline" / name)
            (root / "george" / "theline" / "tls-edited.grg").write_text("artist")
        state = DataLayout(self.data).state / "tvpaint" / "11.json"
        state.write_text(json.dumps({
            "schema_version": 1, "release_id": "1.0", "studio_folder": "theline",
            "profiles": [str(self.standard), str(self.pro)],
        }), encoding="utf-8")
        self.publish("tvpaint", "2.0", {"profile/george/tls-new.grg": "new"})
        self.write_studio_config({"tvpaint": {"11": "2.0"}})
        sync_release("tvpaint", "11", self.config, self.env)
        for root in (self.standard, self.pro):
            self.assertFalse((root / "george" / "theline" / "tls-old.grg").exists())
            self.assertEqual((root / "george" / "theline" / "tls-edited.grg").read_text(), "artist")

    def test_legacy_profile_can_return_after_the_first_migration(self):
        self.publish("tvpaint", "1.0", {"profile/george/tls-old.grg": "old"})
        self.write_studio_config({"tvpaint": {"11": "1.0"}})
        sync_release("tvpaint", "11", self.config, self.env)
        for root in (self.standard, self.pro):
            (root / "george" / "theline").mkdir()
            (root / "george" / "tls-old.grg").rename(root / "george" / "theline" / "tls-old.grg")
        state = DataLayout(self.data).state / "tvpaint" / "11.json"
        state.write_text(json.dumps({
            "schema_version": 1, "release_id": "1.0", "studio_folder": "theline",
            "profiles": [str(self.standard), str(self.pro)],
        }), encoding="utf-8")
        missing = self.pro.parent / "not-yet"
        self.pro.rename(missing)
        self.publish("tvpaint", "2.0", {"profile/george/tls-new.grg": "new"})
        self.write_studio_config({"tvpaint": {"11": "2.0"}})
        sync_release("tvpaint", "11", self.config, self.env)
        missing.rename(self.pro)
        sync_release("tvpaint", "11", self.config, self.env)
        self.assertFalse((self.pro / "george" / "theline" / "tls-old.grg").exists())
        self.assertTrue((self.pro / "george" / "tls-new.grg").is_file())

    def test_existing_manifest_triggers_migration_without_a_new_release(self):
        self.publish("tvpaint", "1.0", {"profile/george/tls-tool.grg": "studio"})
        self.write_studio_config({"tvpaint": {"11": "1.0"}})
        sync_release("tvpaint", "11", self.config, self.env)
        state_path = DataLayout(self.data).state / "tvpaint" / "11.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state.pop("deployment_layout", None)
        for root in (self.standard, self.pro):
            old = root / "george" / "theline"
            old.mkdir()
            (root / "george" / "tls-tool.grg").rename(old / "tls-tool.grg")
            (old / "artist.grg").write_text("personal")
            files = state["profiles"][str(root)]["files"]
            files["george/theline/tls-tool.grg"] = files.pop("george/tls-tool.grg")
        state_path.write_text(json.dumps(state), encoding="utf-8")
        self.assertEqual(check_entry("tvpaint", "11", self.config, self.env).state, UPDATE_AVAILABLE)
        self.assertEqual(sync_entry("tvpaint", "11", self.config, self.env).state, CURRENT)
        for root in (self.standard, self.pro):
            self.assertEqual((root / "george" / "tls-tool.grg").read_text(), "studio")
            self.assertFalse((root / "george" / "theline" / "tls-tool.grg").exists())
            self.assertEqual((root / "george" / "theline" / "artist.grg").read_text(), "personal")

    def test_duplicate_nested_george_script_names_are_rejected_before_profile_changes(self):
        self.publish("tvpaint", "1.0", {
            "profile/george/tls-tool.grg": "first",
            "profile/george/sub/tls-tool.grg": "second",
        })
        self.write_studio_config({"tvpaint": {"11": "1.0"}})
        result = sync_entry("tvpaint", "11", self.config, self.env)
        self.assertEqual(result.state, ERROR)
        self.assertIn("conflicting paths", result.message)
        self.assertEqual(list(self.standard.iterdir()), [])

    def test_george_scripts_are_flattened_but_other_nested_files_keep_their_paths(self):
        self.publish("tvpaint", "1.0", {
            "profile/george/sub/tls-tool.GRG": "script",
            "profile/george/sub/asset.txt": "asset",
        })
        self.write_studio_config({"tvpaint": {"11": "1.0"}})
        sync_release("tvpaint", "11", self.config, self.env)
        for root in (self.standard, self.pro):
            self.assertEqual((root / "george" / "tls-tool.GRG").read_text(), "script")
            self.assertEqual((root / "george" / "sub" / "asset.txt").read_text(), "asset")

    def test_rejects_unsafe_paths_in_the_deployment_manifest(self):
        self.publish("tvpaint", "1.0", {"profile/george/tls-tool.grg": "studio"})
        self.write_studio_config({"tvpaint": {"11": "1.0"}})
        sync_release("tvpaint", "11", self.config, self.env)
        state_path = DataLayout(self.data).state / "tvpaint" / "11.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["profiles"][str(self.standard)]["files"]["../../outside.txt"] = "0" * 64
        state_path.write_text(json.dumps(state), encoding="utf-8")
        outside = self.tmp / "outside.txt"
        outside.write_text("untouched")
        self.assertEqual(sync_entry("tvpaint", "11", self.config, self.env).state, ERROR)
        self.assertEqual(outside.read_text(), "untouched")

    def test_new_profile_needs_deployment_even_when_release_has_not_changed(self):
        self.pro.rename(self.pro.parent / "not-yet")
        self.publish("tvpaint", "1.0", {"profile/george/tls-tool.grg": "studio"})
        self.write_studio_config({"tvpaint": {"11": "1.0"}})
        sync_release("tvpaint", "11", self.config, self.env)
        self.assertEqual(check_entry("tvpaint", "11", self.config, self.env).state, CURRENT)
        (self.pro.parent / "not-yet").rename(self.pro)
        entry = check_entry("tvpaint", "11", self.config, self.env)
        self.assertEqual(entry.state, UPDATE_AVAILABLE)
        self.assertEqual(sync_entry("tvpaint", "11", self.config, self.env).state, CURRENT)
        self.assertTrue((self.pro / "george" / "tls-tool.grg").is_file())

    def test_studio_name_change_keeps_scripts_in_george_root(self):
        self.publish("tvpaint", "1.0", {"profile/george/tls-tool.grg": "studio"})
        config_path = self.write_studio_config({"tvpaint": {"11": "1.0"}})
        sync_release("tvpaint", "11", self.config, self.env)
        document = json.loads(config_path.read_text(encoding="utf-8"))
        document["studio"] = "Example Studio"
        config_path.write_text(json.dumps(document), encoding="utf-8")
        self.assertEqual(check_entry("tvpaint", "11", self.config, self.env).state, CURRENT)
        self.assertEqual(sync_entry("tvpaint", "11", self.config, self.env).state, CURRENT)
        self.assertTrue((self.standard / "george" / "tls-tool.grg").is_file())

    def test_tray_cycle_deploys_from_enabled_studio_selection(self):
        self.publish("tvpaint", "1.0", {"profile/george/tls-tool.grg": "studio"})
        self.write_studio_config({"tvpaint": {"11": "1.0"}})
        config = replace(self.config, hosts={"tvpaint": ("11",)})
        result = model.run_cycle(config, self.env)
        self.assertEqual(result.entries[0].state, CURRENT)
        self.assertTrue((self.standard / "george" / "tls-tool.grg").is_file())

    def test_cli_check_reports_a_new_profile_needs_sync(self):
        self.pro.rename(self.pro.parent / "not-yet")
        self.publish("tvpaint", "1.0", {"profile/george/tls-tool.grg": "studio"})
        self.write_studio_config({"tvpaint": {"11": "1.0"}})
        pipeline = self.tmp / "pipeline"
        pipeline.mkdir()
        (pipeline / "config.json").write_text(json.dumps({
            "schema_version": 1, "remote_repository": str(self.repo), "bundle_repository": str(self.data),
        }), encoding="utf-8")
        with patch.dict(os.environ, self.env), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--pipeline", str(pipeline), "sync", "tvpaint", "11"]), 0)
            (self.pro.parent / "not-yet").rename(self.pro)
            self.assertEqual(main(["--pipeline", str(pipeline), "check", "tvpaint", "11"]), 1)

    def test_selecting_no_bundle_keeps_deployed_files(self):
        self.publish("tvpaint", "1.0", {"profile/george/tls-tool.grg": "studio"})
        self.write_studio_config({"tvpaint": {"11": "1.0"}})
        sync_release("tvpaint", "11", self.config, self.env)
        self.write_studio_config({"tvpaint": {"11": None}})
        entry = sync_entry("tvpaint", "11", self.config, self.env)
        self.assertIn("deployed files are retained", model.describe(entry))
        self.assertTrue((self.standard / "george" / "tls-tool.grg").is_file())

    def test_failure_is_reported_without_selecting_the_release(self):
        self.publish("tvpaint", "1.0", {"profile/george/tls-tool.grg": "studio"})
        self.write_studio_config({"tvpaint": {"11": "1.0"}})
        with patch("localiser.tvpaint._destination", side_effect=PermissionError("blocked")):
            result = sync_entry("tvpaint", "11", self.config, self.env)
        self.assertEqual(result.state, ERROR)
        self.assertIn("blocked", result.message)
        with self.assertRaises(ReleaseUnavailableError):
            prepared_release("tvpaint", "11", self.config)

    def test_interrupted_redeployment_does_not_report_current(self):
        self.publish("tvpaint", "1.0", {"profile/george/tls-tool.grg": "studio"})
        self.write_studio_config({"tvpaint": {"11": "1.0"}})
        sync_release("tvpaint", "11", self.config, self.env)
        with patch("localiser.tvpaint._destination", side_effect=PermissionError("blocked")):
            self.assertEqual(sync_entry("tvpaint", "11", self.config, self.env).state, ERROR)
        self.assertEqual(check_entry("tvpaint", "11", self.config, self.env).state, UPDATE_AVAILABLE)

    def test_linked_profile_destination_is_rejected(self):
        self.publish("tvpaint", "1.0", {"profile/george/tls-tool.grg": "studio"})
        self.write_studio_config({"tvpaint": {"11": "1.0"}})
        linked = self.standard / "george"
        with patch("localiser.tvpaint._is_link", side_effect=lambda path: path == linked):
            result = sync_entry("tvpaint", "11", self.config, self.env)
        self.assertEqual(result.state, ERROR)
        self.assertIn("link", result.message)
        self.assertFalse((self.standard / "george" / "tls-tool.grg").exists())

    def test_linked_obsolete_file_is_not_removed(self):
        self.publish("tvpaint", "1.0", {"profile/george/tls-old.grg": "old"})
        self.write_studio_config({"tvpaint": {"11": "1.0"}})
        sync_release("tvpaint", "11", self.config, self.env)
        old = self.standard / "george" / "tls-old.grg"
        self.publish("tvpaint", "2.0", {"profile/george/tls-new.grg": "new"})
        self.write_studio_config({"tvpaint": {"11": "2.0"}})
        with patch("localiser.tvpaint._is_link", side_effect=lambda path: path == old):
            self.assertEqual(sync_entry("tvpaint", "11", self.config, self.env).state, ERROR)
        self.assertEqual(old.read_text(), "old")
        self.assertEqual(sync_entry("tvpaint", "11", self.config, self.env).state, CURRENT)
        self.assertFalse(old.exists())

    def test_missing_profile_or_missing_profile_payload_is_an_error(self):
        self.publish("tvpaint", "1.0", {"README.md": "missing profile"})
        self.write_studio_config({"tvpaint": {"11": "1.0"}})
        result = sync_entry("tvpaint", "11", self.config, self.env)
        self.assertEqual(result.state, ERROR)
        self.assertIn("profile directory", result.message)
        with self.assertRaisesRegex(LocaliserError, "No existing TVPaint"):
            profile_targets("12", self.env)
        with self.assertRaisesRegex(LocaliserError, "major version"):
            profile_targets("11.7", self.env)

    def test_linux_uses_the_profile_paths_described_in_the_brief(self):
        with patch("localiser.tvpaint.sys.platform", "linux"):
            root = self.tmp / "home" / ".tvp" / "tvp animation 11"
            root.mkdir(parents=True)
            self.assertEqual(profile_targets("11", {"HOME": str(root.parent.parent)}), [root])

    def test_blueprint_contains_the_profile_tree_and_launch_is_disabled(self):
        source, _ = blueprint_sources("tvpaint")
        expected = {"Brushes", "CustomPanel", "filterstack", "FSF", "george", "icons", "keymaps", "mixers",
                    "opacitymaps", "particlelibs", "plugins", "templates"}
        self.assertEqual({path.name for path in (source / "profile").iterdir()}, expected)
        with self.assertRaisesRegex(LocaliserError, "start it normally"):
            launch_environment("tvpaint", "11", self.config, self.env)
