"""Initialize paths for the Nuke toolchain loader."""
import os
from pathlib import Path

core = Path(__file__).resolve().parent
root = core.parent
os.environ["TLA_COMP_CORE"] = str(core)
os.environ["TLA_COMP_PIPELINE_ROOT"] = str(root)
os.environ["TLA_COMP_TOOLCHAINS"] = str(root / "toolchains")
