# TVPaint profile deployment blueprint

In admin mode, open **Create**, choose **A local pipeline bundle**, select **TVPaint** and
**A new pipeline blueprint**, and click **Create bundle**. The resulting
`<local releases>/dev/tvpaint/<version tag>/` folder is your staging area. Open it using the folder
button beside the result, add your files, then use **Publish new studio bundle** and select that
development bundle. Publishing requires a writable folder repository; for an HTTPS repository,
publish to a local staging repository and upload the resulting release and studio config separately.

Put files under `profile/` using paths relative to the TVPaint user profile. A George script at
`profile/george/tls-my-tool.grg` deploys to `george/tls-my-tool.grg`. Scripts in nested George
folders also deploy to the George root; duplicate script names are rejected. Other files retain
their relative paths. Use a distinctive `tls-` prefix for studio tools to reduce name collisions.
Other folders mirror the default TVPaint 11 profile and deploy unchanged; add any other files or
folders there as needed, including `profile/config.ini` only if you intend to replace it.

Publishing creates a normal immutable `tvpaint` bundle. Select it for the major version (`11` for
TVPaint 11.7) in the studio config, then sync. The localiser tracks deployed files separately for each
existing Standard and Pro profile in `<local releases>/state/tvpaint/<series>.json`. On update it
skips identical files, overwrites matching paths, and removes previously managed files absent from the
new bundle, even if those files were edited locally. Unmanaged files are not removed, but an existing
file at a new bundle path is overwritten and becomes managed. This applies to every profile path,
including `config.ini`: remove it from a later bundle only if it should be deleted from the profile.
Blueprint `.gitkeep` placeholders are not copied into the development bundle.

Checks detect missing or edited managed files; sync restores them, including during automatic sync.
Selecting no bundle retains deployed files. When upgrading an older deployment without a file
manifest, only files still matching its cached bundle can be identified as managed; other existing
files are retained unless a new bundle explicitly overwrites them. If that cached bundle is missing,
or the older deployment was interrupted, sync reports an error rather than guessing ownership.
Existing tracked scripts in the previous studio-named George folder are moved to the George root on
the next sync, even if the selected bundle has not changed; unrelated files in that folder are kept.

TVPX files are packages for importing custom panels and brushes, not established profile brush files.
Copying a TVPX into `Brushes` has not been verified to install it. To import one, drag it into TVPaint
and follow the installation prompts; see the [TVPaint TVPX guide](https://doc.tvpaint.com/docs/custom-panels/tvpx-format).

Windows profiles are `%APPDATA%/tvp animation 11/default` and
`%APPDATA%/tvp animation 11 pro/default`. On Linux they are `~/.tvp/tvp animation 11` and
`~/.tvp/tvp animation 11 pro`. Profiles must already exist. TVPaint can be started normally;
deployment does not depend on a launcher or environment variable. Changes may require restarting
TVPaint. If deployment fails, some files may already have changed; fix the reported error and sync
again. The manifest tracks incomplete work so a retry can reconcile it.

The bundle's root README and shared Python packages are not copied into the TVPaint profile.
