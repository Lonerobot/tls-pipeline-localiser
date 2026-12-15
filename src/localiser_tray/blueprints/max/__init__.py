"""3ds Max bundle entry: expose scripts and install the folder-driven THE LINE menu."""
import os
import sys

scripts = os.path.join(os.path.dirname(__file__), "scripts")
if os.path.isdir(scripts) and scripts not in sys.path:
    sys.path.append(scripts)

print("TLS pipeline: 3ds Max bundle started")

from .LineTools import menu

menu.install()
