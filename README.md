# THE LINE Pipeline Localiser

The localiser publishes, synchronises and launches versioned pipeline bundles for Maya, 3ds Max, Nuke, Harmony and Blender, and deploys TVPaint profile files. The core is Python-standard-library-only; the optional tray app manages updates, settings and launches.

Sync resolves a studio selection for each host and application series, installs and verifies the bundle, then atomically selects it. Hosts start from the prepared local selection without network access. Releases are immutable, failed updates leave the previous selection usable, and running applications keep their current release until restarted. TVPaint is different: sync reconciles bundle files in existing user profiles, overwriting matching paths and removing previously managed files no longer in the bundle; a failed deployment can leave partial changes.

## Getting started

The experimental Windows installer installs per user under `%LOCALAPPDATA%\Programs\TheLinePipeline`. It includes the tray app, Python runtime and host bootstrap code, but not bundle releases. On first run, Settings defaults to the internal studio repository `P:\pipeline\repository` and `<Documents>\TheLine\pipeline\bundles`; both can be changed. Existing configuration and bundles are retained on upgrade and uninstall.

Open the tray's **Settings** to connect to a folder or HTTPS repository. To create a shared repository, open admin mode and choose **Create repository** on the Create tab; enter a studio name and optionally a logo. Create a local bundle from a host blueprint, add your tools, then publish it and select the release. See [studio setup](structure/data/studio-branding-and-setup.md) and [bundle creation](structure/data/installing-for-a-user.md#the-tray-app).

On a new installation, choose the installed application versions to use in Settings. If none are selected, the pipeline follows the studio's installed applications.

Use the tray launcher to start an application with its pipeline environment. Double-click the tray icon for the launcher, or right-click for shortcuts and settings. Hold Shift when choosing **Settings...** for admin mode, which exposes bundle creation, publishing and studio release selection. The installer does not configure startup hooks for other launchers; optional per-user provisioning is described in [installation](structure/data/installing-for-a-user.md).

Build the installer on Windows with Python 3.11+ and Inno Setup 6:

```powershell
.\packaging\windows\build.ps1
```

The build produces `dist\installer\TheLinePipeline-Setup-<version>-x64.exe` and runs packaged application and offline pipeline smoke tests. Clean-account or VM validation is still required.

## Command line

Install the package, or put `src` on `PYTHONPATH`, then prepare and launch a host:

```powershell
python -m localiser --pipeline "C:\THE-LINE\pipeline" sync maya 2026
python -m localiser --pipeline "C:\THE-LINE\pipeline" check maya 2026
python -m localiser --pipeline "C:\THE-LINE\pipeline" launch maya 2026 "C:\Program Files\Autodesk\Maya2026\bin\maya.exe"
```

Omit `--pipeline` when `TLS_PIPELINE` is set. `check` returns 0 when current, 1 when an update is needed and 2 on error; `sync` returns 0 on success and 2 on error. Launch never syncs. The tray and CLI supply the pipeline environment to the child process, not the persistent user environment.

`pull <host> <release>` installs without selecting. `TLS_PIPELINE_<HOST>_BUNDLE` pins an installed release for a session, while `TLS_PIPELINE_<HOST>_SOURCE` runs an unpublished source in place. See [release overrides](structure/data/running-other-releases.md), [environment variables and AYON examples](structure/data/environment-variables.md), and [bundle publishing](structure/data/making-a-new-bundle.md).

Harmony requires a separate 64-bit Python 3.9 installation for its internal console; see [Harmony setup](structure/data/bundle-layout.md#harmony). The 3ds Max host ID is `max`; older configurations and releases using another ID are not migrated automatically. See [Max setup](structure/data/bundle-layout.md#3ds-max).

TVPaint uses profile deployment rather than a launcher. See its [blueprint](src/localiser_tray/blueprints/tvpaint/README.md) for the profile layout, George scripts, and overwrite behavior.

## Repository

- [`src/localiser/`](src/localiser): core, publisher, sync and launch commands.
- [`src/localiser_tray/`](src/localiser_tray): optional PySide6 tray application (`pip install .[tray]`).
- [`structure/`](structure): host bootstraps, shared code, sample bundle sources and a test workstation. The [data documentation](structure/DATA.md) explains the layout and workflows.
- [`tests/`](tests): automated tests; tray GUI tests run offscreen when PySide6 is installed.
- [`discovery-tests/`](discovery-tests): retained host-lifecycle research scripts and findings.

To run the tests from the repository root:

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -t .
```

The supported Python floor is 3.11. See the [discovery worksheet](.copilot/03_user_discovery.md) and [open decisions](.copilot/02_open_decisions.md) for historical findings and remaining validation.
