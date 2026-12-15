# Maya pipeline blueprint

This bundle exposes its root and top-level folders on Python's search path and installs the script-library menu.
Add Python or MEL scripts one folder below `LineTools/`: folders beginning with `_` appear at the top level;
other folders become submenus. Rebuild the menu or restart Maya after adding scripts.
The bundled `tls_common` package supplies shared logging.

After publishing, add the appropriate series to the shared repository's existing `hosts` object:

```json
"maya": {
    "2026": {"bundle_version": "0.0.0"}
}
```

Replace the series and release ID with those you use, then sync and restart Maya.
