"""The Max bundle's folder-driven menu and mixed-language runner."""
import contextlib
import importlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

BUNDLE = Path(__file__).resolve().parents[1] / "structure" / "bundle_sources" / "max" / "1.0.0"


class MaxLibraryTests(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(BUNDLE))
        self.addCleanup(sys.path.remove, str(BUNDLE))
        self.lib = importlib.import_module("LineTools.scriptLibrary")
        for name in list(sys.modules):
            if name == "LineTools" or name.startswith("LineTools."):
                self.addCleanup(sys.modules.pop, name, None)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def write(self, relative, text=""):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_scanning_groups_mixed_scripts_without_executing_them(self):
        self.write("_global/helloListener.py", "raise RuntimeError('must not execute')")
        self.write("anim/runThing.ms")
        self.write("anim/legacy.MSE")
        for relative in ("anim/__init__.py", "anim/notes.txt", "anim/package/hidden.py", ".hidden/x.py", "__cache/x.py"):
            self.write(relative)
        self.write("empty/notes.txt")
        library = self.lib.scan(self.root)
        self.assertEqual([(s.section, s.title) for s in library.top_level], [("_global", "Hello Listener")])
        self.assertEqual([(s.name, s.title) for s in library.sections], [("anim", "Anim")])
        self.assertEqual([s.file_name for s in library.sections[0].scripts], ["legacy.MSE", "runThing.ms"])
        self.write("rig/newTool.py")
        self.assertEqual([s.name for s in self.lib.scan(self.root).sections], ["anim", "rig"])

    def test_python_runs_as_main_and_reads_edits_on_each_click(self):
        marker = self.root / "marker.txt"
        script = self.write(
            "tools/python.py",
            f"if __name__ == '__main__':\n    from pathlib import Path\n    Path({str(marker)!r}).write_text('one')\n",
        )
        self.assertEqual(self.lib.run_script("tools", script.name, self.root), self.lib.RAN)
        self.assertEqual(marker.read_text(), "one")
        script.write_text(script.read_text().replace("'one'", "'two'"), encoding="utf-8")
        self.assertEqual(self.lib.run_script("tools", script.name, self.root), self.lib.RAN)
        self.assertEqual(marker.read_text(), "two")

    def test_maxscript_and_encrypted_maxscript_use_filein_without_string_evaluation(self):
        runtime = SimpleNamespace(fileIn=Mock())
        with patch.dict(sys.modules, {"pymxs": SimpleNamespace(runtime=runtime)}):
            for name in ("tool.ms", "legacy.mse"):
                path = self.write("tools/" + name)
                self.assertEqual(self.lib.run_script("tools", name, self.root), self.lib.RAN)
                runtime.fileIn.assert_called_with(str(path), quiet=True)

    def test_failures_notify_and_never_report_success_or_execute_outside_library(self):
        self.write("tools/bad.py", "raise RuntimeError('example failure')")
        self.write("outside.py", "raise RuntimeError('must not execute')")
        for section, name in (("tools", "bad.py"), ("tools", "missing.ms"), ("..", "outside.py")):
            with self.subTest(name=name), self.assertLogs("tls.max.line_tools.library", level="ERROR"), \
                    contextlib.redirect_stdout(io.StringIO()) as output:
                notify = Mock()
                self.assertEqual(self.lib.run_script(section, name, self.root, notify), self.lib.FAILED)
                notify.assert_called_once()
                self.assertNotIn("[LINE SCRIPT]", output.getvalue())

    def test_batch_does_not_import_qt_or_install_menu_callbacks(self):
        menu = importlib.import_module("LineTools.menu")
        runtime = SimpleNamespace(maxOps=SimpleNamespace(isInNonInteractiveMode=lambda: True), callbacks=Mock())
        with patch.dict(sys.modules, {"pymxs": SimpleNamespace(runtime=runtime)}), patch.object(menu, "_reload_configuration") as build:
            menu.install()
        build.assert_not_called()
        runtime.callbacks.addScript.assert_not_called()

    def test_native_registration_uses_stable_ids_and_restores_menu_on_configuration_reload(self):
        menu_module = importlib.import_module("LineTools.menu")
        self.write("_global/top.py", "print('clicked')")
        self.write("examples/hello.ms")
        bar = Mock()
        runtime = SimpleNamespace(
            Name=str, callbacks=Mock(), macros=Mock(),
            maxOps=SimpleNamespace(isInNonInteractiveMode=lambda: False),
        )
        runtime.callbacks.notificationParam.return_value = SimpleNamespace(mainMenuBar=bar)
        timer = Mock()
        with patch.dict(sys.modules, {
            "pymxs": SimpleNamespace(runtime=runtime),
            "PySide6.QtCore": SimpleNamespace(QTimer=timer),
        }):
            menu_module.install(self.root)
            runtime.callbacks.removeScripts.assert_called_once_with(id=menu_module.MENU_NAME)
            args = runtime.callbacks.addScript.call_args
            self.assertEqual(args.args[0], "cuiRegisterMenus")
            callback = args.args[1]
            timer.singleShot.assert_called_once_with(0, menu_module._ensure_registered)
            callback()
            first_ids = [call.args[0] for call in bar.mock_calls if call[0].endswith("CreateAction")]
            self.assertTrue(menu_module._registered)
            with patch.object(menu_module, "_reload_configuration") as reload_config:
                menu_module._ensure_registered()
                reload_config.assert_not_called()
            bar.reset_mock()
            callback()
            self.assertEqual(first_ids, [call.args[0] for call in bar.mock_calls if call[0].endswith("CreateAction")])
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(runtime.TLSLineRun("_global", "top.py"), self.lib.RAN)
            self.assertIn("clicked", output.getvalue())
            runtime.TLSLineRebuild()
            timer.singleShot.assert_called_with(0, menu_module._reload_configuration)

    def test_macro_commands_quote_script_paths_not_python_code(self):
        menu_module = importlib.import_module("LineTools.menu")
        runtime = SimpleNamespace(macros=Mock())
        with patch.dict(sys.modules, {"pymxs": SimpleNamespace(runtime=runtime)}):
            menu_module._add_script(Mock(), self.lib.Script("tools", 'say"hello.ms', "Say Hello"))
        body = runtime.macros.new.call_args.args[-1]
        self.assertEqual(body, 'on execute do (TLSLineRun "tools" "say\\"hello.ms")')
