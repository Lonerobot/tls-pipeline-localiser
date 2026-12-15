## What each area is

<!-- ![Folder map grouped by who writes each area](../../docs/diagrams/folder-map.svg) -->

<img src="../../docs/diagrams/folder-map.svg" alt="Folder map grouped by who writes each area" width="400">



| Area | Role | Written by |
|---|---|---|
| `bundle_sources/` | Source folders, one per release. This is where bundles are authored. | You |
| `shared_sources/` | Packages every bundle needs, such as `tls_common` (logging). Copied into each bundle at publish time. | You |
| `THE-LINE/pipeline/fake_remote_repository/hosts/` | Stand-in for the network share: the zip and a manifest holding its sha256. | `build_test_workstation.py`, through `localiser publish` (wipes and republishes all of `hosts/` every run) |
| `THE-LINE/pipeline/fake_remote_repository/config.json` | The studio default: which bundle version each host and DCC series uses. | You, by hand |
| `THE-LINE/pipeline/localiser/` | A copy of `src/localiser`, as the installer would place it. | `build_test_workstation.py` |
| `THE-LINE/pipeline/bundles/` | Local store of extracted bundles, plus the per-host selection under `state/`. | `localiser sync` |
| `THE-LINE/pipeline/bootstrap/<host>/` | Stable stubs the DCCs find through their environment variables. | You, by hand |
| `THE-LINE/pipeline/config.json` | Local machine config pointing at the remote and the bundle store. | You, by hand |
| `THE-LINE/pipeline/__init__.py` | Shared entry the stubs call: loads the prepared bundle and runs its entry point. | You, by hand |
| `run_host.py` | Launches a DCC with the environment variables the studio would set. | You run it |

`fake_remote_repository/hosts/`, `localiser/` and `bundles/` are gitignored and can be regenerated.

