# 3ds Max pipeline blueprint

The bundle installs a folder-driven menu in 3ds Max 2025 and later. Add Python, MAXScript or encrypted
MAXScript files one folder below `LineTools/`: `_` folders appear at the top level, and other folders
become submenus. Use **Rebuild Menu** after changes. Optional native startup, script, macro and icon
directories are `startup/`, `scripts/`, `macros/` and `icons/` at the bundle root.

After publishing, add the appropriate series to the shared repository's existing `hosts` object:

```json
"max": {
    "2027": {"bundle_version": "0.0.0"}
}
```

Replace the series and release ID with those you use, then sync and restart Max.
