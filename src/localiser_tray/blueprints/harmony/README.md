# Harmony pipeline blueprint

Add native Harmony JavaScript files under `scripts/`. The launcher supplies that folder through
`TOONBOOM_GLOBAL_SCRIPT_LOCATION`. Harmony's Python console also requires an installed 64-bit Python 3.9.

After publishing, add the appropriate series to the shared repository's existing `hosts` object:

```json
"harmony": {
    "24": {"bundle_version": "0.0.0"}
}
```

Replace the series and release ID with those you use, then sync and restart Harmony.
