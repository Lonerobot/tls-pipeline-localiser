"""THE LINE menu, registered through Max 2025+'s native CUI menu API."""
import importlib
import logging
import os
from functools import partial
from uuid import UUID, uuid5

from . import scriptLibrary

log = logging.getLogger("tls.max.line_tools.menu")
MENU_NAME = "TheLinePipelineMenu"
CATEGORY = "THE LINE Pipeline"
NAMESPACE = UUID("ca570c8b-8379-479c-94d8-bba40a3ef937")
_registered = False


def studio_name():
    return os.environ.get("TLS_PIPELINE_STUDIO_NAME", "").strip() or "THE LINE"


def _id(name):
    return str(uuid5(NAMESPACE, name))


def _mxs_string(text):
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r") + '"'


def _notify(text):
    from pymxs import runtime as rt

    rt.messageBox(text, title=studio_name())


def show_about():
    about = importlib.import_module("tls_pipeline.about")
    _notify(about.text("max"))


def _add_action(parent, key, title, command):
    from pymxs import runtime as rt

    name = "TLS_" + uuid5(NAMESPACE, key).hex
    rt.macros.new(CATEGORY, name, title, title, "on execute do (" + command + ")")
    parent.CreateAction(_id(key), 647394, name + "`" + CATEGORY, title=title)


def build(root=None):
    """Called only during cuiRegisterMenus, with Max's active menu manager."""
    from pymxs import runtime as rt

    global _registered
    library = scriptLibrary.scan(root)
    manager = rt.callbacks.notificationParam()
    menu = manager.mainMenuBar.CreateSubMenu(_id("menu"), studio_name())
    for script in library.top_level:
        _add_script(menu, script)
    if library.top_level and library.sections:
        menu.CreateSeparator(_id("top-level-separator"))
    for section in library.sections:
        submenu = menu.CreateSubMenu(_id("section/" + section.name), section.title)
        for script in section.scripts:
            _add_script(submenu, script)
    menu.CreateSeparator(_id("footer-separator"))
    _add_action(menu, "rebuild", "Rebuild Menu", "TLSLineRebuild()")
    _add_action(menu, "about", "About {} Pipeline...".format(studio_name()), "TLSLineAbout()")
    _registered = True
    print("TLS pipeline: THE LINE menu built")


def _add_script(parent, script):
    key = "script/" + script.section + "/" + script.file_name
    command = "TLSLineRun " + _mxs_string(script.section) + " " + _mxs_string(script.file_name)
    _add_action(parent, key, script.title, command)


def _register(root=None):
    try:
        build(root)
    except Exception:
        log.exception("Failed to build THE LINE menu")


def _reload_configuration():
    from pymxs import runtime as rt

    manager = rt.maxOps.GetICuiMenuMgr()
    manager.LoadConfiguration(manager.GetCurrentConfiguration())


def _schedule_rebuild():
    from PySide6.QtCore import QTimer

    QTimer.singleShot(0, _reload_configuration)


def _ensure_registered():
    # User startup scripts can load after the initial cuiRegisterMenus notification.
    if not _registered:
        _reload_configuration()


def install(root=None):
    from pymxs import runtime as rt

    if rt.maxOps.isInNonInteractiveMode():
        return
    from PySide6.QtCore import QTimer

    global _registered
    _registered = False
    rt.TLSLineRun = partial(scriptLibrary.run_script, root=root, notify=_notify)
    rt.TLSLineRebuild = _schedule_rebuild
    rt.TLSLineAbout = show_about
    callback_id = rt.Name(MENU_NAME)
    rt.callbacks.removeScripts(id=callback_id)
    rt.callbacks.addScript(rt.Name("cuiRegisterMenus"), partial(_register, root), id=callback_id)
    QTimer.singleShot(0, _ensure_registered)
