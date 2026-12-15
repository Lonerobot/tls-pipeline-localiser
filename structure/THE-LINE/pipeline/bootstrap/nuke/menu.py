"""Nuke bootstrap menu: Help > About THE LINE Pipeline. Nuke runs menu.py only in the GUI, after init.py has
started the pipeline, so by now the session's release is in the environment.
"""
import importlib
import os
import traceback

import nuke


def _about():
    try:
        message = importlib.import_module("tls_pipeline.about").text("nuke")
    except Exception:
        message = "THE LINE pipeline\n\nNo pipeline bundle is loaded in this session."
    nuke.message("<pre>{}</pre>".format(message.replace("&", "&amp;").replace("<", "&lt;")))


try:
    studio = os.environ.get("TLS_PIPELINE_STUDIO_NAME", "").strip() or "THE LINE"
    nuke.menu("Nuke").addCommand("Help/About {} Pipeline".format(studio), _about)
except Exception:
    traceback.print_exc()
    print("TLS pipeline: could not add the About menu item")
