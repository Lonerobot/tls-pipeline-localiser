"""3ds Max bootstrap, called from the MAXScript startup wrapper."""
import importlib.util
import os
import sys
import traceback


def _load_pipeline():
    if "tls_pipeline" not in sys.modules:
        root = os.environ["TLS_PIPELINE"]
        spec = importlib.util.spec_from_file_location(
            "tls_pipeline", os.path.join(root, "__init__.py"), submodule_search_locations=[root]
        )
        module = importlib.util.module_from_spec(spec)
        sys.modules["tls_pipeline"] = module
        spec.loader.exec_module(module)
    return sys.modules["tls_pipeline"]


try:
    _series = os.environ["ADSK_3DSMAX_MAJOR_VERSION"]
    _load_pipeline().start("max", _series)
except Exception:
    traceback.print_exc()
    print("TLS pipeline: failed to localise for 3ds Max")
