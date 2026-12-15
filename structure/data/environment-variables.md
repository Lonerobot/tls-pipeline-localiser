## Environment variables

The environment is only ever supplied to the process that starts a host; nothing is written to the user's persistent environment (the registry), because a persistent value is global, outlives the tool that set it and is hard to administer. A host gets its environment from one of:

- **AYON**, as part of its own launch of a host (the same variables below).
- **The tray app's launcher and rocket buttons** (the Launcher window, and the Status tab, one per enabled application and version), which start the installed program with the variables below for that process only (`localiser.launch.launch_host`). The `launch` command and `run_host.py` do the same from a terminal.

Maya, Nuke and Blender can also find the stub without any variable through the per-user entries `provision` installs (above, optional); the tray app doesn't install them.

Every host also has an **About** item that shows the release, where it came from (studio default, pinned or unpublished source) and the bundle path: Nuke under Help (`bootstrap/nuke/menu.py`), Blender under Help (the stub; only when a bundle is loaded) and Maya as the last item of the THE LINE menu (`LineTools/menu.py`, so it ships with the Maya bundle). The text comes from `pipeline/about.py`, which reads the variables below, so a host needs no other access to the pipeline.

| Variable | Set by | Value |
|---|---|---|
| `TLS_PIPELINE` | AYON / the tray's Launch / `run_host.py` | the pipeline root (`structure/THE-LINE/pipeline`) |
| `PYTHONPATH` (Maya), `NUKE_PATH`, `BLENDER_SYSTEM_SCRIPTS` | AYON / the tray's Launch / `run_host.py` | `<root>/bootstrap/<host>` |
| `TOONBOOM_GLOBAL_SCRIPT_LOCATION` (Harmony) | AYON / the tray's Launch | `<selected bundle>/scripts`, a single native JavaScript directory |
| `TLS_PIPELINE_MAYA` / `_NUKE` / `_BLENDER` | the localiser | the resolved bundle path |
| `TLS_PIPELINE_<HOST>_RELEASE`, `TLS_PIPELINE_<HOST>_MODE` | the localiser | what this session is running: the release id (`1.1.0`, or `dev-<name>`) and `studio` (following the studio config), `pinned` or `dev`. Identity only: set at startup for anything in the DCC to read (a Nuke label `[getenv TLS_PIPELINE_NUKE_RELEASE]`, MEL `getenv`), never read back by the core. Different from the `_BUNDLE` and `_SOURCE` inputs below. |
| `TLS_PIPELINE_<HOST>_BUNDLE` | you / AYON hook | pin this session to an installed release (also what `sync` selects) |
| `TLS_PIPELINE_<HOST>_SOURCE` | you / the tray's Override | run a bundle source folder or a clone in place (dev mode) |
| `TLS_PIPELINE_SHARED_SOURCES` | you | folders of shared packages put on `sys.path` for a dev source (`;`-separated on Windows) |
| `TLS_PIPELINE_REPOSITORY` | your organisation / you | the pipeline repository (a folder or https address); overrides `remote_repository` and locks it in the tray app |
| `BLENDER_CUSTOM_SPLASH` | the Blender stub | the bundle's `splash/splash.png`, when present |

### AYON launch examples

These are Windows application-environment entries for AYON Applications. `{LOCALAPPDATA}` is expanded from AYON's inherited environment. The stubs read `config.json` in `TLS_PIPELINE`, so AYON does not need to specify the bundle download directory. Install the app and start the tray once to deploy the pipeline code; sync/download the required bundles before launching a DCC. Startup is local-only and never downloads a missing release.

Installer 0.1.6 defaults new installations to `{LOCALAPPDATA}\TheLine\pipeline\bundles`, beside the pipeline code. Existing configurations retain their saved bundle location; upgrading does not move downloaded releases.

The examples below pin each host to its already installed `1.0.0` release. Replace that ID with the actual installed release for each host. To follow the release last selected by sync instead, omit the corresponding `TLS_PIPELINE_<HOST>_BUNDLE` entry.

**Nuke**

```json
{
    "TLS_PIPELINE": "{LOCALAPPDATA}\\TheLine\\pipeline",
    "NUKE_PATH": [
        "{LOCALAPPDATA}\\TheLine\\pipeline\\bootstrap\\nuke",
        "{NUKE_PATH}"
    ],
    "TLS_PIPELINE_NUKE_BUNDLE": "1.0.0"
}
```

**Maya**

```json
{
    "TLS_PIPELINE": "{LOCALAPPDATA}\\TheLine\\pipeline",
    "PYTHONPATH": [
        "{LOCALAPPDATA}\\TheLine\\pipeline\\bootstrap\\maya",
        "{PYTHONPATH}"
    ],
    "TLS_PIPELINE_MAYA_BUNDLE": "1.0.0"
}
```

**Blender**

```json
{
    "TLS_PIPELINE": "{LOCALAPPDATA}\\TheLine\\pipeline",
    "BLENDER_SYSTEM_SCRIPTS": "{LOCALAPPDATA}\\TheLine\\pipeline\\bootstrap\\blender",
    "TLS_PIPELINE_BLENDER_BUNDLE": "1.0.0"
}
```

The Maya and Nuke examples prepend the bootstrap folder and preserve existing path entries with `"{PYTHONPATH}"` and `"{NUKE_PATH}"`; do not replace either entire path with just the bootstrap folder. AYON joins these lists using the platform's path separator (`;` on Windows). These self-references assume the corresponding variable is already defined in the inherited environment; omit an undefined self-reference because AYON leaves missing tokens literal. Blender accepts a single `BLENDER_SYSTEM_SCRIPTS` directory, not a path list.

`TLS_PIPELINE_<HOST>_BUNDLE` takes a release ID, not a folder path. Remove the corresponding `TLS_PIPELINE_<HOST>_SOURCE` variable when using a pin: source mode takes precedence. Do not point `_SOURCE` at a downloaded release under `bundles\hosts\<host>\<release>`; use `_BUNDLE` and let the local config locate the installed release.

`TLS_PIPELINE_<HOST>_SOURCE` is only for an unpublished source folder or local development clone. A correctly published bundle is self-contained and needs no `TLS_PIPELINE_SHARED_SOURCES`. An ordinary raw source that keeps shared packages elsewhere can set `TLS_PIPELINE_SHARED_SOURCES` to the parent folder containing those packages (for example `D:\repos\tls-pipeline-localiser\structure\shared_sources`), not to `tls_common` itself. Clones are already complete bundles and do not use that variable; missing dependencies in a clone must be included in the clone.
