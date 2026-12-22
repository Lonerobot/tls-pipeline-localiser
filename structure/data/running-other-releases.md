## Running something other than the selected release

These launch and session override workflows do not apply to TVPaint: the tray has no TVPaint launcher
or development-bundle override. TVPaint sync deploys its selected bundle into user profiles; see
the [TVPaint blueprint](../../src/localiser_tray/blueprints/tvpaint/README.md). A CLI `sync --bundle`
also changes the deployed profile files, rather than creating a temporary session.

`sync` selects one release per host and series for the whole machine. Three tools run something else without touching that selection:

| Need | How |
|---|---|
| Install a release now, for later use | `python -m localiser pull <host> <release>`. It installs but does not select, and it is the only step that needs the remote. |
| Run an installed release for one session, such as a project | Set `TLS_PIPELINE_<HOST>_BUNDLE=<release>`, or `launch --bundle <release> <host> <series> <exe>`. Startup never downloads, so the release must have been pulled; otherwise it fails and says which `pull` to run. |
| Test an unpublished bundle source | Set `TLS_PIPELINE_<HOST>_SOURCE=<source folder>` and `TLS_PIPELINE_SHARED_SOURCES=<folder of shared packages>`, or `launch --source <dir> --shared <dir> ...`, or `python structure/run_host.py <host> --source <dir>`. |

Dev mode runs the source **where it is**: nothing is copied. (It used to copy the source into `bundles/dev/<host>/<random>/` each time, and since a DCC can start several processes, one start left several 18 MB copies; the tray removes any such leftovers.) The entry point comes from the host defaults or `bundle.json`, and the shared packages are put on `sys.path` from their own folders (`TLS_PIPELINE_SHARED_SOURCES`) instead of being merged in, so each restart picks up your edits to the source and to the shared packages. A source that ships a package with a shared package's name is refused, as a publish would. There is no zip, no checksum and no remote. A folder made on the Create tab is already a complete bundle and runs the same way, with no shared folders needed.

Choose the individual host and version source folder, such as `structure/bundle_sources/max/1.0.0`, not its parent `bundle_sources/`. For Python-bootstrap hosts, creating or running a dev bundle requires `__init__.py` in the bundle's `python_root` (`startup/__init__.py` for Blender by default); an existing clone missing it must be recreated from the correct source or repaired by its owner. Harmony's script-only bundles do not require a Python entry.

A session starts with the first of these that applies: the source folder, then the pin, then the release `sync` selected. A source or pin that can't be used is an error, never a quiet fallback. The pipeline entry prints `RUNNING UNPUBLISHED SOURCE` or `PINNED ... bundle` so a session can't pass for a normal one. Both variables apply to every series of their host, and both only ever come from the environment, never from shared configuration. Treat a source folder like any code you run: the variable decides what executes in the DCC.

`sync` honours the same pin variable, and `sync --bundle <release>` is the shortcut: it selects that release machine-wide instead of the studio default, which stays sticky until the next plain `sync`. Options go before the host, because everything after the series belongs to the DCC command.

