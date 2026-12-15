## Shared code

Bundles are per host, so code every host needs lives in `shared_sources/<package>/`, and the core's publisher (`localiser.plan_bundle` / `python -m localiser publish --shared <folder>`) merges each package into every bundle before zipping: to the bundle root, or to `modules/` for Blender. A release therefore stays one self-contained, checksummed zip that works offline, and rolling back a bundle rolls back its shared code too. A bundle can't ship a package with the same name as a shared one.

The entry point puts that folder on `sys.path` (Maya's and Nuke's bundle root, Blender's `<bundle>/modules`) and then `from tls_common import MayaLogger` (or `BlenderLogger`, `NukeLogger`).

### Logging: `tls_common`

All loggers live under one stdlib logger, `tls`, which owns the handler and format and does not propagate, so nothing prints twice through a host's or AYON's own handlers. Each tool subclasses its host class:

```python
from tls_common import MayaLogger

class PlayblastLogger(MayaLogger):
    NAME = "playblast"          # logs as tls.maya.playblast

PlayblastLogger.info("Output path %s", path)
```

A host class overrides `make_handler()` if stdout isn't the right place. `get_logger("name")` returns a plain stdlib logger under `tls` for code that prefers one.

| Variable | Effect |
|---|---|
| `TLS_LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` or a number. Default `INFO`. |
| `TLS_LOG_FILE` | A file that also receives `INFO` and above. |

