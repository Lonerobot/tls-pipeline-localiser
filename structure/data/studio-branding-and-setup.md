## Studio branding and setup

The shared repository's `config.json` (not the machine's pipeline-root config) can include an optional studio name alongside its existing `hosts` entries:

```json
{
    "schema_version": 1,
    "studio": "Example Studio",
    "hosts": {}
}
```

Keep the existing `hosts` when adding branding. The studio name must be nonempty and at most 128 characters. For a folder repository, place at most one PNG or SVG of any name (up to 2 MiB) beside `config.json`; it is discovered automatically. Multiple images or an invalid image produce a warning. Without a usable logo the bundled white THE LINE logo is displayed; without `studio` the default name is THE LINE. HTTPS repositories use the bundled logo because static hosting cannot reliably enumerate files.

Existing `studio` objects remain readable. For a folder repository, an older `studio.logo` path is used only if no image is present beside the config; a missing logo is treated as absent. To migrate, replace the object with the name string and move the logo beside `config.json`. Older clients that expect an object cannot read the new string format; update them before changing an existing repository.

The manager refreshes branding in the background on startup and checks; it keeps a validated, repository-specific snapshot under the local bundle store's `state/branding/`. A missing or invalid logo clears the cached logo; other refresh errors leave the snapshot intact but show the bundled logo until branding is refreshed. The Settings warning reports branding errors. DCC startup only reads local state and exposes `TLS_PIPELINE_STUDIO_NAME` to the current process, including for AYON launches; no persistent user environment is changed. The launcher, manager and About displays use the name, and newly published bundles using `tls_common` include it in log output without changing logger names. Published bundles are immutable: update and publish a new release to change their menus or shared logger.

In admin mode, the Create tab's **Create repository** form creates a shared folder config and optionally copies the selected logo beside it, then saves this machine's connection. An existing single valid logo can also be used. The operation never replaces an existing config or logo, and reports write failures. Initial config publication uses a non-replacing rename on Windows and requires hard-link support on other platforms to avoid overwriting a concurrent creation. If local settings cannot be saved after creation, the error reports the created config path so it can be connected manually. A new repository has no releases: publish bundles and select the releases before launching DCCs. HTTPS repositories are connect-only, and `TLS_PIPELINE_REPOSITORY` prevents changing the managed repository.

