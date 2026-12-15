# Blender pipeline blueprint

The bundle starts with an empty Blender pipeline and shared `tls_common` logging. Add Blender
extensions under `extensions/<id>/`, legacy add-ons under `addons/`, and Python modules under
`modules/`. Optional asset libraries live under `assets/TLP_<name>/`, and a custom splash at
`splash/splash.png`. Restart Blender after changes.

After publishing, add the appropriate series to the shared repository's existing `hosts` object:

```json
"blender": {
    "5.2": {"bundle_version": "0.0.0"}
}
```

Replace the series and release ID with those you use, then sync and restart Blender.
