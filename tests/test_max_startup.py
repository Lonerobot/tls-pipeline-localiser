"""3ds Max launch paths and the Python side of its startup bridge."""
import io
import json
import os
import runpy
import sys
from pathlib import Path
from unittest.mock import patch

from localiser import ReleaseUnavailableError, install_pipeline_code, sync_release
from localiser.launch import launch_environment
from localiser.sync import MAX_LAUNCH_RELEASE, startup_release

from .helpers import WorkstationTestCase


class MaxStartupTests(WorkstationTestCase):
    def setUp(self):
        super().setUp()
        self.pipeline = self.tmp / "pipeline"
        self.pipeline.mkdir()
        (self.pipeline / "config.json").write_text(json.dumps({
            "schema_version": 1, "remote_repository": str(self.repo), "bundle_repository": str(self.data),
        }), encoding="utf-8")
        install_pipeline_code(self.pipeline)
        self.write_studio_config({"max": {"2027": "1.0"}})
        self.publish("max", "1.0", {
            "__init__.py": "import os; os.environ['MAX_BUNDLE_RAN'] = '1.0'\n",
            "scripts/tool.ms": "",
            "startup/tool.ms": "",
            "macros/tool.mcr": "",
            "icons/tool.png": "",
        })
        self.release = sync_release("max", "2027", self.config, {})

    def test_launch_adds_existing_bundle_folders_without_overwriting_inherited_paths(self):
        base = {
            "TLS_PIPELINE": str(self.pipeline),
            "ADSK_3DSMAX_STARTUPSCRIPTS_ADDON_DIR": "other-startup",
            "ADSK_3DSMAX_SCRIPTS_ADDON_DIR": "other-scripts",
            "ADSK_3DSMAX_MACROS_ADDON_DIR": "other-macros",
            "ADSK_3DSMAX_ICONS_ADDON_DIR": "other-icons",
        }
        before = dict(base)
        env = launch_environment("max", "2027", self.config, base)
        self.assertEqual(env["ADSK_3DSMAX_STARTUPSCRIPTS_ADDON_DIR"].split(os.pathsep), [
            str(self.pipeline / "bootstrap" / "max" / "startup"), "other-startup",
            str(self.release.release_root / "startup")
        ])
        for folder, variable in (
            ("scripts", "ADSK_3DSMAX_SCRIPTS_ADDON_DIR"),
            ("macros", "ADSK_3DSMAX_MACROS_ADDON_DIR"),
            ("icons", "ADSK_3DSMAX_ICONS_ADDON_DIR"),
        ):
            self.assertEqual(env[variable].split(os.pathsep), ["other-" + folder, str(self.release.release_root / folder)])
        self.assertEqual(env["TLS_PIPELINE_MAX"], str(self.release.release_root))
        self.assertEqual(base, before)

    def test_bootstrap_runs_the_release_selected_at_launch_even_if_selection_changes(self):
        env = launch_environment("max", "2027", self.config, {"TLS_PIPELINE": str(self.pipeline)})
        self.publish("max", "2.0", {"__init__.py": "import os; os.environ['MAX_BUNDLE_RAN'] = '2.0'\n"})
        self.write_studio_config({"max": {"2027": "2.0"}})
        sync_release("max", "2027", self.config, {})
        self.assertEqual(env[MAX_LAUNCH_RELEASE], "1.0")
        self.assertEqual(startup_release("max", "2027", self.config, env).release_id, "1.0")
        env["ADSK_3DSMAX_MAJOR_VERSION"] = "2027"
        modules = {name: module for name, module in sys.modules.items() if not name.startswith("tls_pipeline")}
        with patch.dict(os.environ, env, clear=True), patch.dict(sys.modules, modules, clear=True):
            runpy.run_path(str(self.pipeline / "bootstrap" / "max" / "bootstrap.py"))
            self.assertEqual(os.environ["MAX_BUNDLE_RAN"], "1.0")

    def test_dev_source_is_exposed_without_copying_and_optional_folders_are_not_added(self):
        source = self.tmp / "development"
        source.mkdir()
        (source / "__init__.py").write_text("", encoding="utf-8")
        env = launch_environment("max", "2027", self.config, {
            "TLS_PIPELINE": str(self.pipeline),
            "TLS_PIPELINE_MAX_SOURCE": str(source),
            MAX_LAUNCH_RELEASE: "stale",
        })
        self.assertEqual(env["TLS_PIPELINE_MAX"], str(source))
        self.assertEqual(env["TLS_PIPELINE_MAX_MODE"], "dev")
        self.assertNotIn(MAX_LAUNCH_RELEASE, env)
        self.assertNotIn("ADSK_3DSMAX_MACROS_ADDON_DIR", env)
        self.assertFalse((self.data / "dev").exists())

    def test_bootstrap_reports_missing_max_version(self):
        with patch.dict(os.environ, {"TLS_PIPELINE": str(self.pipeline)}, clear=True), \
                patch("sys.stderr", new_callable=io.StringIO) as errors, \
                patch("sys.stdout", new_callable=io.StringIO):
            runpy.run_path(str(self.pipeline / "bootstrap" / "max" / "bootstrap.py"))
        self.assertIn("ADSK_3DSMAX_MAJOR_VERSION", errors.getvalue())

    def test_missing_launch_snapshot_is_an_error_not_a_fallback(self):
        with self.assertRaisesRegex(ReleaseUnavailableError, "selected when 3ds Max was launched"):
            startup_release("max", "2027", self.config, {MAX_LAUNCH_RELEASE: "missing"})

    def test_disabled_max_does_not_expose_bundle_scripts(self):
        from dataclasses import replace

        config = replace(self.config, hosts={"maya": ("2026",)})
        env = launch_environment("max", "2027", config, {"TLS_PIPELINE": str(self.pipeline)})
        self.assertEqual(
            env["ADSK_3DSMAX_STARTUPSCRIPTS_ADDON_DIR"], str(self.pipeline / "bootstrap" / "max" / "startup")
        )
        self.assertNotIn("ADSK_3DSMAX_SCRIPTS_ADDON_DIR", env)
        self.assertNotIn("ADSK_3DSMAX_MACROS_ADDON_DIR", env)
        self.assertNotIn("ADSK_3DSMAX_ICONS_ADDON_DIR", env)
