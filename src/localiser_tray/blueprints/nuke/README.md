# Nuke pipeline blueprint

The bundle initializes the Nuke core and its configurable toolchain loader without example tools.
Add toolchain folders under `toolchains/` and configure `core/toolchains.json`; optional drop-in
plugins belong in individual `plugins/<tool>/` folders with their own `init.py` or `menu.py`.
The shared `tls_common` package provides logging. Restart Nuke after changes.
Shortcuts are disabled initially; `core/shortcuts.json` supports node and script actions.
Studio-specific utility actions need their own functions under `core/python/shortcuts/`.

After publishing, add the appropriate series to the shared repository's existing `hosts` object:

```json
"nuke": {
    "17.0": {"bundle_version": "0.0.0"}
}
```

Replace the series and release ID with those you use, then sync and restart Nuke.
