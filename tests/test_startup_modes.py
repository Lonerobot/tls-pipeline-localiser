"""Pulling, pinning and dev mode: running something other than the selected release, without changing it."""
import contextlib
import importlib.util
import io
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

from localiser import (
    ConfigError,
    LocaliserError,
    PublishError,
    ReleaseUnavailableError,
    clean_legacy_dev_copies,
    prepared_release,
    pull_release,
    startup_release,
    sync_release,
)
from localiser.__main__ import main
from localiser.branding import refresh_branding
from localiser.layout import CLONE_MARKER, DataLayout
from localiser.resolve import override_variable
from localiser.sync import SHARED_VARIABLE, source_variable

from .helpers import SERIES, WorkstationTestCase

STRUCTURE = Path(__file__).resolve().parents[1] / "structure"


class StartupModeTests(WorkstationTestCase):
    def setUp(self):
        super().setUp()
        self.pipeline = self.tmp / "pipeline"
        self.pipeline.mkdir()
        (self.pipeline / "config.json").write_text(json.dumps({
            "schema_version": 1,
            "remote_repository": str(self.repo),
            "bundle_repository": str(self.data),
        }), encoding="utf-8")
        self.write_studio_config({"maya": "1.0"})
        self.publish("maya", "1.0", {"__init__.py": "VALUE = 'default'\n"})
        self.publish("maya", "1.1", {"__init__.py": "VALUE = 'pinned'\n"})
        self.selected = sync_release("maya", SERIES, self.config, {})

    def startup(self, env=None):
        return startup_release("maya", SERIES, self.config, env or {})

    def source_folder(self, files=None, name="2.0"):
        folder = self.tmp / "work" / name
        for relative, text in (files or {"__init__.py": "VALUE = 'dev'\n"}).items():
            path = folder / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return folder

    def cli(self, *args):
        with patch.dict(os.environ, {}, clear=True), contextlib.redirect_stdout(io.StringIO()) as output:
            with contextlib.redirect_stderr(io.StringIO()) as errors:
                status = main(["--pipeline", str(self.pipeline), *args])
        return status, output.getvalue(), errors.getvalue()

    # pull

    def test_pull_installs_without_selecting(self):
        release = pull_release("maya", "1.1", self.config)
        self.assertTrue(release.python_root.is_dir())
        self.assertEqual(prepared_release("maya", SERIES, self.config).release_id, "1.0")

    def test_pull_of_an_unpublished_release_fails_clearly(self):
        with self.assertRaises(ReleaseUnavailableError):
            pull_release("maya", "9.9", self.config)

    def test_pull_command(self):
        status, output, _ = self.cli("pull", "maya", "1.1")
        self.assertEqual(status, 0)
        self.assertIn("Not selected", output)
        self.assertIn(override_variable("maya") + "=1.1", output)
        self.assertEqual(prepared_release("maya", SERIES, self.config).release_id, "1.0")

    # pin

    def test_no_pin_starts_with_the_selected_release(self):
        self.assertEqual(self.startup().release_id, "1.0")
        self.assertEqual(self.startup().source, "prepared")

    def test_pin_uses_the_installed_release_for_this_session_only(self):
        pull_release("maya", "1.1", self.config)
        pinned = self.startup({override_variable("maya"): "1.1"})
        self.assertEqual((pinned.release_id, pinned.source), ("1.1", "pinned"))
        self.assertEqual(prepared_release("maya", SERIES, self.config).release_id, "1.0")

    def test_pin_never_downloads(self):
        with self.assertRaisesRegex(ReleaseUnavailableError, "localiser pull maya 1.1"):
            self.startup({override_variable("maya"): "1.1"})
        self.assertFalse(DataLayout(self.data).release_dir("maya", "1.1").exists())

    def test_invalid_pin_is_an_error_and_blank_is_ignored(self):
        with self.assertRaises(ConfigError):
            self.startup({override_variable("maya"): "../escape"})
        self.assertEqual(self.startup({override_variable("maya"): "  "}).release_id, "1.0")

    def test_pin_applies_to_its_host_only(self):
        pull_release("maya", "1.1", self.config)
        self.assertEqual(self.startup({override_variable("nuke"): "1.1"}).release_id, "1.0")

    # dev

    def test_dev_runs_the_source_in_place_with_shared_folders_on_the_path(self):
        source = self.source_folder({"__init__.py": "VALUE = 'dev'\n", "tool/a.py": "X = 1\n"})
        shared = self.tmp / "shared"
        (shared / "tls_common").mkdir(parents=True)
        (shared / "tls_common" / "__init__.py").write_text("", encoding="utf-8")
        release = self.startup({source_variable("maya"): str(source), SHARED_VARIABLE: str(shared)})
        self.assertEqual((release.source, release.release_id), ("dev", "dev-2.0"))
        self.assertEqual(release.release_root, source.resolve())
        self.assertEqual(release.python_root, source.resolve())
        self.assertEqual(release.extra_paths, (str(shared.resolve()),))

    def test_dev_never_copies_the_source_however_often_it_starts(self):
        env = {source_variable("maya"): str(self.source_folder())}
        for _ in range(5):
            self.startup(env)
        self.assertFalse(DataLayout(self.data).dev.exists())

    def test_dev_source_that_ships_a_shared_package_is_refused(self):
        source = self.source_folder({"__init__.py": "", "tls_common/__init__.py": ""})
        shared = self.tmp / "shared"
        (shared / "tls_common").mkdir(parents=True)
        with self.assertRaises(PublishError):
            self.startup({source_variable("maya"): str(source), SHARED_VARIABLE: str(shared)})

    def test_dev_changes_no_selection_and_needs_no_remote(self):
        self.repo.rename(self.tmp / "offline")
        before = {p: p.read_bytes() for p in (self.data / "state").rglob("*") if p.is_file()}
        release = self.startup({source_variable("maya"): str(self.source_folder())})
        self.assertEqual(release.source, "dev")
        self.assertEqual(before, {p: p.read_bytes() for p in (self.data / "state").rglob("*") if p.is_file()})
        self.assertEqual(prepared_release("maya", SERIES, self.config).release_id, "1.0")

    def test_dev_takes_precedence_over_a_pin(self):
        pull_release("maya", "1.1", self.config)
        env = {override_variable("maya"): "1.1", source_variable("maya"): str(self.source_folder())}
        self.assertEqual(self.startup(env).source, "dev")

    def test_dev_source_that_cannot_be_used_is_an_error_not_a_fallback(self):
        with self.assertRaises(PublishError):
            self.startup({source_variable("maya"): str(self.tmp / "nowhere")})

    def test_blender_dev_uses_the_host_entry_point(self):
        source = self.source_folder({"startup/__init__.py": "", "addons/a/__init__.py": ""}, name="1.5")
        release = startup_release("blender", "5.2", self.config, {source_variable("blender"): str(source)})
        self.assertEqual(release.release_root, source.resolve())
        self.assertEqual(release.python_root, source.resolve() / "startup")

    def test_a_clone_is_run_in_place_using_its_own_python_root(self):
        clone = self.source_folder({"startup/__init__.py": "", CLONE_MARKER: json.dumps({"python_root": "startup"})}, name="mine")
        release = startup_release("blender", "5.2", self.config, {source_variable("blender"): str(clone)})
        self.assertEqual((release.release_id, release.python_root), ("dev-mine", clone.resolve() / "startup"))
        self.assertEqual(release.extra_paths, ())

    def test_a_clone_missing_its_entry_is_rejected_before_launch(self):
        clone = self.source_folder({"wrong/tool.py": "", CLONE_MARKER: json.dumps({"python_root": "."})})
        with self.assertRaisesRegex(PublishError, "__init__.py"):
            self.startup({source_variable("maya"): str(clone)})

    def test_an_uncloned_source_missing_its_entry_is_rejected(self):
        source = self.source_folder({"other/tool.py": ""})
        with self.assertRaisesRegex(PublishError, "__init__.py"):
            self.startup({source_variable("maya"): str(source)})

    def test_only_legacy_throwaway_copies_are_cleaned_never_clones(self):
        host_dir = DataLayout(self.data).dev / "maya"
        legacy, clone, other = host_dir / "0a1b2c3d", host_dir / "1a2b3c4d", host_dir / "my-fix"
        (legacy / "2.0").mkdir(parents=True)
        (legacy / "2.0" / "__init__.py").write_text("", encoding="utf-8")
        clone.mkdir(parents=True)
        (clone / CLONE_MARKER).write_text("{}", encoding="utf-8")
        other.mkdir()
        self.assertEqual(clean_legacy_dev_copies(self.config), 1)
        self.assertFalse(legacy.exists())
        self.assertTrue(clone.exists() and other.exists())

    # launch

    def launch_check(self, *options, code):
        # Options go before the host: everything after the series belongs to the DCC command.
        return self.cli("launch", *options, "maya", SERIES, sys.executable, "-c", code)

    def test_launch_bundle_pins_the_child_and_leaves_the_selection(self):
        pull_release("maya", "1.1", self.config)
        code = (
            "import os, sys; "
            "sys.exit(0 if os.environ['TLS_PIPELINE_MAYA'].endswith('1.1') "
            "and os.environ['TLS_PIPELINE_MAYA_BUNDLE'] == '1.1' else 3)"
        )
        status, _, error = self.launch_check("--bundle", "1.1", code=code)
        self.assertEqual((status, error), (0, ""))
        self.assertEqual(prepared_release("maya", SERIES, self.config).release_id, "1.0")

    def test_launch_bundle_that_is_not_installed_fails_before_starting(self):
        status, _, error = self.launch_check("--bundle", "1.1", code="raise SystemExit(0)")
        self.assertEqual(status, 2)
        self.assertIn("localiser pull maya 1.1", error)

    def test_launch_source_hands_the_child_the_source_and_shared_folders(self):
        source = self.source_folder()
        shared = self.tmp / "shared"
        shared.mkdir()
        code = (
            "import os, sys; "
            f"sys.exit(0 if os.environ['TLS_PIPELINE_MAYA_SOURCE'] == {str(source)!r} "
            f"and os.environ['TLS_PIPELINE_SHARED_SOURCES'] == {str(shared)!r} "
            "and 'TLS_PIPELINE_MAYA' not in os.environ else 3)"
        )
        status, _, error = self.launch_check("--source", str(source), "--shared", str(shared), code=code)
        self.assertEqual((status, error), (0, ""))

    def test_launch_source_that_cannot_be_used_fails_before_starting(self):
        status, _, error = self.launch_check("--source", str(self.tmp / "nowhere"), code="raise SystemExit(0)")
        self.assertEqual(status, 2)
        self.assertIn("source folder not found", error)

    def test_sync_bundle_selects_that_release_machine_wide(self):
        status, output, _ = self.cli("sync", "maya", SERIES, "--bundle", "1.1")
        self.assertEqual(status, 0)
        self.assertIn("1.1", output)
        self.assertEqual(prepared_release("maya", SERIES, self.config).release_id, "1.1")

    # the host entry

    def test_host_reads_cached_studio_name_without_accessing_the_repository(self):
        document = json.loads((self.repo / "config.json").read_text(encoding="utf-8"))
        document["studio"] = {"name": "Offline Studio"}
        (self.repo / "config.json").write_text(json.dumps(document), encoding="utf-8")
        refresh_branding(self.config)
        entry = STRUCTURE / "THE-LINE" / "pipeline" / "__init__.py"
        spec = importlib.util.spec_from_file_location("test_pipeline_brand", entry)
        pipeline = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pipeline)
        with patch.dict(sys.modules, {"test_pipeline_brand.localiser": sys.modules["localiser"]}), \
                patch.dict(os.environ, {"TLS_PIPELINE": str(self.pipeline)}, clear=True), \
                patch("localiser.repository.FolderRepository.read_text", side_effect=AssertionError("network access")), \
                patch("localiser.branding.os.path.realpath", side_effect=AssertionError("remote path resolution")):
            pipeline.start("maya", SERIES)
            self.assertEqual(os.environ["TLS_PIPELINE_STUDIO_NAME"], "Offline Studio")

    def test_the_host_entry_runs_a_dev_source_and_says_so(self):
        entry = STRUCTURE / "THE-LINE" / "pipeline" / "__init__.py"
        if not entry.is_file():
            self.skipTest("pipeline entry not present")
        spec = importlib.util.spec_from_file_location("test_pipeline_dev", entry)
        pipeline = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pipeline)
        source = self.source_folder({"__init__.py": "VALUE = 'from dev source'\n"})
        env = {"TLS_PIPELINE": str(self.pipeline), source_variable("maya"): str(source)}
        shown = io.StringIO()
        with patch.dict(sys.modules, {"test_pipeline_dev.localiser": sys.modules["localiser"]}), \
                patch.dict(os.environ, env), contextlib.redirect_stdout(shown):
            release = pipeline.start("maya", SERIES)
            self.assertEqual(sys.modules["tls_bundle_maya"].VALUE, "from dev source")
        self.assertEqual(release.source, "dev")
        self.assertIn("UNPUBLISHED", shown.getvalue())
        self.assertIn(str(source), shown.getvalue())

    def test_the_host_entry_imports_shared_packages_from_where_they_are(self):
        entry = STRUCTURE / "THE-LINE" / "pipeline" / "__init__.py"
        if not entry.is_file():
            self.skipTest("pipeline entry not present")
        spec = importlib.util.spec_from_file_location("test_pipeline_dev2", entry)
        pipeline = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pipeline)
        shared = self.tmp / "shared"
        (shared / "tls_shared_probe").mkdir(parents=True)
        (shared / "tls_shared_probe" / "__init__.py").write_text("WHERE = 'shared'\n", encoding="utf-8")
        source = self.source_folder({"__init__.py": "import tls_shared_probe\nVALUE = tls_shared_probe.WHERE\n"})
        env = {"TLS_PIPELINE": str(self.pipeline), source_variable("maya"): str(source), SHARED_VARIABLE: str(shared)}
        saved_path = list(sys.path)
        try:
            with patch.dict(sys.modules, {"test_pipeline_dev2.localiser": sys.modules["localiser"]}), \
                    patch.dict(os.environ, env), contextlib.redirect_stdout(io.StringIO()):
                pipeline.start("maya", SERIES)
                self.assertEqual(sys.modules["tls_bundle_maya"].VALUE, "shared")
        finally:
            sys.path[:] = saved_path
            sys.modules.pop("tls_shared_probe", None)
