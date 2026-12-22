## Bundle layout

### Adding an application

The supported applications are defined in code, not config: `HOSTS` in [`src/localiser/hosts.py`](../../src/localiser/hosts.py), one `HostInfo` each: the id used everywhere (config, folders, variables), the display name, `discovery_variable` (the variable a launcher sets so the DCC finds its stub: `PYTHONPATH`, `NUKE_PATH`, `BLENDER_SYSTEM_SCRIPTS`), `python_root` and `shared_destination` (the bundle layout), `install_folder` and `install_pattern` (how installed versions are found under Program Files) and `executable`. Around it:

| What | Where |
|---|---|
| Icon, shown in every window | `src/localiser/icons/<id>.png` |
| The stub the DCC runs | `structure/THE-LINE/pipeline/bootstrap/<id>/` |
| Which bundle each version gets | the studio config's `hosts.<id>` (edited in admin mode) |
| Which versions a user runs | the local config's `hosts` (the "Applications to keep up to date" tickboxes) |

Config only chooses among what `HOSTS` defines. A new application needs a `HOSTS` entry, an icon and a bundle source, plus an appropriate integration: most hosts use a stub, while TVPaint deploys profile files directly. Making the list configurable is possible later but isn't done.

The Create tab also ships a starter blueprint for each supported host. It creates a local development bundle containing host-appropriate startup or profile structure, shared logging and a README with configuration guidance, but no example tools. Add tools to that bundle, publish it, and select the published release in the studio config. Harmony starts with an empty `scripts/` directory; Blender places shared packages under `modules/`; TVPaint starts with a `profile/` tree. Published sources remain available as a separate direct-publish option.

For Python-bootstrap hosts the bundle's entry point is `<python_root>/__init__.py`; Harmony and TVPaint do not require one. The publisher uses `python_root` `startup` and shared destination `modules` for Blender, and `.` for both for other hosts. A `bundle.json` at the root of a source folder overrides them (`{"schema_version": 1, "python_root": "...", "shared_destination": "..."}`); it is publishing metadata and isn't shipped in the zip.

### TVPaint

TVPaint is deployed into existing user profiles during sync, not launched by the tray. Its bundle uses
`profile/` instead of a Python entry point; George `.grg` scripts deploy to the profile's `george`
root. The [TVPaint blueprint](../../src/localiser_tray/blueprints/tvpaint/README.md) covers staging,
file ownership, cleanup, migration and the unresolved TVPX brush workflow.

### Harmony

Harmony is discovered under the standard Program Files roots, including `Program Files (x86)`, with series such as `24` or `25.2`. Its bundle must contain `scripts/` with the native JavaScript tools; no Python `__init__.py` entry is required. The tray/CLI launch environment sets `TOONBOOM_GLOBAL_SCRIPT_LOCATION` directly to that directory in the prepared, pinned or development bundle. Harmony searches this directory for `.js` files; it does not run our Python bootstrap. Missing `scripts/` stops the launch with an error.

`TOONBOOM_GLOBAL_SCRIPT_LOCATION` is one directory, not a semicolon-separated search path, so an inherited value is replaced in the launched process only. The launch also exposes `TLS_PIPELINE_HARMONY`, `_RELEASE` and `_MODE` for that same bundle, including when a development source runs in place. AYON should use `localiser.launch.launch_environment` to obtain the same environment.

Harmony's internal Python console separately requires an installed 64-bit Python 3.9 runtime (also in Harmony 25.2). The launcher discovers and validates it, then supplies `PYTHON_LIB_PATH` and prepends its folder to the child's `PATH`; it neither installs Python nor changes the user's persistent environment. The localiser core still runs in the tray/launcher's Python 3.11+ process, not inside Harmony's Python 3.9. The existing sample `TB_sceneOpened.js` depends on AYON and OpenHarmony; those dependencies must be supplied separately.

On Windows, discovery checks PythonCore registry entries, standard installation folders and `PATH`. The interpreter must be 64-bit Python 3.9 with `python39.dll` beside `python.exe`. An explicit local config override takes precedence:

```json
"python_homes": {
    "harmony": "C:\\Python39"
}
```

Without the override, an inherited `PYTHON_LIB_PATH` is validated before automatic discovery. An invalid explicit path or a missing compatible runtime stops the launch with an error. Existing `PYTHONPATH` is retained. See [Harmony's Python documentation](https://docs.toonboom.com/help/harmony-24/premium/go/scripting/python/index.html).

### 3ds Max

The host id is **`max`**, matching AYON's convention. Use it in local and studio config keys, CLI commands, release manifests (`package_id`), overrides, `hosts/max/`, `dev/max/`, `bootstrap/max/` and `bundle_sources/max/`. All host ids start with a letter; there is no numeric-prefix exception or legacy alias. The environment uses `TLS_PIPELINE_MAX`, `_SOURCE`, `_BUNDLE`, `_RELEASE`, `_MODE` and `_LAUNCH_RELEASE`; the loaded bundle package is `tls_bundle_max`.

The `max` host supports Max 2025 and later: earlier releases embed Python older than this project's Python 3.11 minimum. The tray and CLI use Autodesk's unchanged `ADSK_3DSMAX_STARTUPSCRIPTS_ADDON_DIR` to find `bootstrap/max/startup/tls_pipeline.ms`. Max runs that MAXScript, which loads the Python bootstrap and the locally prepared bundle entry. Autodesk documents `.py` files in startup folders as ignored; call Python from a `.ms` script with `python.ExecuteFile`. The Python bootstrap is outside the startup search folder to prevent duplicate execution. The product display name, `3dsmax.exe` executable and `ADSK_3DSMAX_*` vendor variables must retain their Autodesk names.

For example, the local config enables `"hosts": {"max": ["2027"]}`. The studio config selects `"hosts": {"max": {"2027": {"bundle_version": "1.0.0"}}}`. The fake repository config includes this entry.

This is a clean host-id change, not an automatic migration. Recreate existing local configuration, overrides and bundles using `max`, and republish releases under that id before restarting the tray. Renaming a published directory alone is insufficient: its manifest still identifies the original package. Existing user and shared-repository data is not rewritten.

The bundle can optionally contain `scripts/`, `startup/`, `macros/` and `icons/`. The launcher adds existing directories to the corresponding `ADSK_3DSMAX_*_ADDON_DIR` search paths before Max starts, preserving inherited paths. Max loads its supported MAXScript startup and macro files normally; `scripts/` is also added to Python's import path by the sample bundle entry. The selected release is held for the session even if sync changes the default during launch. Development sources run in place. AYON must use `localiser.launch.launch_environment` (or provide equivalent bundle and bootstrap paths before starting Max); changing these Max environment variables after startup is too late.

#### Drop-in MacroScripts

The sample bundle includes a dedicated `macros/` directory beside `__init__.py`, separate from `LineTools/`. Drop `.mcr` files directly into this directory in a development clone, or include them when publishing a new bundle. The launcher exposes the selected bundle's directory through `ADSK_3DSMAX_MACROS_ADDON_DIR` before Max starts; restart Max after adding files. No copying into the user's macros directory or explicit `fileIn` loop is needed.

Each file must define a named `macroScript` with a category. Put the tool's executable body in an `on execute do` handler so registration does not launch the tool. Max registers the actions for users to assign manually through its Customize User Interface/Menu Editor; the pipeline does not add these actions to **THE LINE** or change user UI assignments. Keep names and categories stable to preserve those assignments.

The `.py`/`.ms`/`.mse` script runner deliberately excludes `.mcr`: registering a MacroScript is different from executing an ordinary script. Renaming an `.ms` file to `.mcr` is not sufficient; wrap its launch code in a MacroScript definition. **Rebuild Menu** only refreshes the script-runner menu, not native MacroScript discovery.

The sample source is `structure/bundle_sources/max/1.0.0/`. Publish it as host `max` and select a bundle for the Max series in the studio config before syncing and launching. The tray does not provision Max into user startup folders.

The sample bundle adds a native **THE LINE** menu through Max 2025+'s `cuiRegisterMenus` callback (never in batch). This replaces the legacy `menuMan` API. Like Maya's library, it scans one folder level beneath `LineTools/`: `_`-prefixed folders contribute top-level items, other folders become submenus, and empty, hidden and `__`-prefixed folders are ignored. Python `.py` scripts run as `__main__`; `.ms` and encrypted `.mse` files run through MAXScript `fileIn`. Scripts are read afresh on each click. Nested packages are not scanned.

Use **Rebuild Menu** after adding or renaming scripts. This reloads the current menu configuration in memory; the callback also restores the menu whenever Max reloads that configuration. If the bundle loads after the initial menu-registration event, it requests one deferred reload so the menu appears at startup. No menu preset or user-profile startup file is written. Actions use stable GUIDs and named MacroScript wrappers registered with Max (which records wrappers in its normal usermacros location); script bodies stay in the active bundle. **About THE LINE Pipeline...** shows the running bundle's release, mode and path. Script errors print a traceback to the MAXScript Listener and show a warning dialog.

Examples ship in `LineTools/_global/helloListener.py` (Python listener output) and `LineTools/examples/` (MAXScript listener output, MAXScript message box and Python message box). Add scripts beside these examples in a development clone, then rebuild the menu; changes to this repository's sample source do not update an existing independent clone.

A Blender bundle may contain, all optional apart from `startup/`:

| Folder | What the Blender stub does with it |
|---|---|
| `startup/` | The bundle entry point, run during startup. |
| `splash/splash.png` | Sets `BLENDER_CUSTOM_SPLASH` to this file. |
| `extensions/<id>/` | Local extension repository `tls_pipeline`. Each folder needs a `blender_manifest.toml` and must be named after its `id`. |
| `addons/<name>/` | Legacy add-ons (`bl_info`). Keep extensions out of this folder, or Blender lists them twice. |
| `assets/TLP_<name>/` | Each immediate `TLP_` folder becomes an asset library named after the folder, using Link imports and absolute paths (relative paths disabled). |
| `modules/`, `presets/` | Available through the `THELINE_PIPELINE` script directory, which points at the bundle root. |

Everything in `extensions/` and `addons/` is enabled and recorded in the user's preferences. Each launch rewrites the script-directory and repository paths and drops `tls_pipeline` extensions the release no longer ships.

`TLP_` is reserved for pipeline-owned asset library names. Each launch updates matching libraries to the active bundle, enforces Link imports and disables relative paths, and removes stale or duplicate `TLP_` entries, even if the bundle has no `assets/` directory. Other libraries and asset files are never removed or changed, and startup does not explicitly save user preferences. Non-prefixed folders and loose files directly under `assets/` are ignored. The `.blend` files must contain assets marked in Blender; categories within a library are Blender catalogs (`blender_assets.cats.txt`), not simply subfolders.

A Maya bundle's root `__init__.py` is its entry point (`python_root` is `.`), and it does two things at startup:

- **Paths:** it appends the bundle root and each top-level directory to `sys.path`, last so nothing already on the path is shadowed. `import playblast_plus` and `import LineTools` work, and so does `from anim.PublishPlusCreator import ui`.
- **Menu:** `LineTools/menu.py` builds a **THE LINE** menu by scanning the folders in `LineTools/` on every Maya start, so a new script or folder appears with no menu definition to maintain. Scripts in `_`-prefixed folders (`_global`, `_scene`) are listed at the top level, every other folder becomes a submenu, and empty folders are skipped. Each script runs as `__main__`, so keep its code under `if __name__ == "__main__":`. There is no menu in batch or `mayapy` sessions.
- **Missing tools:** a script that needs a module the bundle doesn't ship (one AYON provides, say) declares it at the top, for example `REQUIRES = {"dwpicker": "comes from the AYON tool descriptor"}`, or a plain list of names. The runner checks before running, logs one warning line without a traceback, and shows the same text as a viewport message. The menu tooltip lists what the script needs. An undeclared missing import gets the same treatment.

A Nuke bundle's root `__init__.py` adds `core/` with `nuke.pluginAddPath`, so Nuke runs `core/init.py` once the stub returns and `core/menu.py` when the UI loads. Everything is derived from where `core/` sits, so nothing depends on `NUKE_PATH`, which stays the studio's. `core/init.py` exports `TLA_COMP_CORE` (the core folder), `TLA_COMP_PIPELINE_ROOT` and `TLA_COMP_TOOLCHAINS`, and `toolchains/<name>/` holds one copy of each tool with no version folders. The release id is the version shown in the banner. Runtime logs go to `bundles/logs` (set as `TLS_LOG_DIR` by the entry), never into a release. `core/utils/PipelineLogger.py` keeps its API but sits on `tls_common`: every pipeline logger is `tls.nuke.<name>`, the console and daily `pipeline_<date>.log` handlers live on the `tls` logger, and Nuke's and AYON's root logger is left alone.

Nuke bundles can also ship **self-contained drop-in plugins**, independently of the configured toolchains:

```text
<bundle>/
    __init__.py
    plugins/
        example_tool/
            init.py
            menu.py
            example_tool.py
            gizmos/
```

After the bundle entry loads successfully, the stable Nuke bootstrap adds each immediate directory under `plugins/` with `nuke.pluginAddPath`, using absolute paths in alphabetical order and skipping paths already registered. Nuke handles each plugin's `init.py` at startup and `menu.py` in GUI sessions; Python modules such as `example_tool.py` become importable but are not automatically imported. Hidden folders, `__`-prefixed internal/cache folders and loose files directly under `plugins/` are ignored. The directory is optional, and nothing is registered if no bundle is selected.

Each plugin owns its imports, menu commands and nested paths. For example, `example_tool/init.py` can expose its gizmos with:

```python
from pathlib import Path
import nuke

nuke.pluginAddPath(str(Path(__file__).resolve().parent / "gizmos"))
```

Its `menu.py` can import `example_tool` and add the tool's menu commands. The bootstrap does not recursively flatten plugin contents, import every `.py` file or generate menus. No toolchain JSON entry is needed for these plugins; existing `core/`, configured `toolchains/`, disabled toolchains and user paths are unchanged. Include only plugins intended to run, because their startup scripts execute as normal Nuke plugins. A `plugins/` directory does not replace the required bundle entry point. Installed machines need the updated stable bootstrap to use this convention.

