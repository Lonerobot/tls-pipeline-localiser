## Making a new bundle

<!-- ![New bundle workflow](../../docs/diagrams/new-bundle-workflow.svg) -->

<img src="../../docs/diagrams/new-bundle-workflow.svg" alt="New bundle workflow" width="400">



Do not add to `fake_remote_repository`: it is generated, and the build script deletes anything placed there.

1. Create `structure/bundle_sources/<host>/<new version>/`. For Blender, copy the previous version as a starting point.
2. Run `python structure/build_test_workstation.py`. It publishes every version found in `bundle_sources`, including the new one, using the core's publisher. To publish just one bundle, anywhere, run `python -m localiser publish <source folder> <host> <version> --shared structure/shared_sources [--remote <repository>]`. Without `--remote` it publishes to `remote_repository` in the pipeline config.
3. In `fake_remote_repository/config.json`, set that host and series to `"bundle_version": "<new version>"`.
4. Sync, then restart the DCC:

   ```powershell
   $env:PYTHONPATH = "src"
   .\.venv\Scripts\python.exe -m localiser --pipeline structure\THE-LINE\pipeline sync blender 5.2
   ```

   Use `maya 2026` or `nuke 17.0` for the other hosts.

Without step 3, sync keeps resolving the old version: the new bundle is published but never selected.

Release IDs are immutable. If you change a version's contents after publishing it, rebuild and also delete its local copy first, otherwise sync keeps the old one:

- `THE-LINE/pipeline/bundles/hosts/<host>/<version>/`
- `THE-LINE/pipeline/bundles/state/manifests/<host>/<version>.json`

If you delete bundles from `bundles/` by hand, run sync again. The selection under `state/prepared/` remains, and DCC startup reports "prepared bundle is incomplete" until sync reinstalls it.

